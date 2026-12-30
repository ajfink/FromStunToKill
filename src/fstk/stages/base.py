"""Stage framework.

A stage is a class that *declares* its contract and implements three steps:

    plan(ctx, params)            → StepPlan     (pure-ish: resolves paths, estimates space)
    run(ctx, plan)               → StepOutput   (does the work; proposes measurements)
    verify(ctx, plan, output)    → list[str]    (artifact validation; empty list = pass)

Stages never write the manifest themselves. They *propose* values through
``StepOutput.measurements`` (each with evidence fingerprints); the engine commits them in
one journaled transaction **only after verify passes**. A failed or unverified run leaves
the manifest untouched.

Declared contract (used by the engine, the docs generator, and the UI):

* ``requires``      – gates that must pass before ``plan`` (values set, artifacts present,
                      approvals current, operator choices);
* ``writes``        – manifest keys the stage may propose (anything else is refused);
* ``resource``      – scheduling class (network / prep / compute / gpu) or None;
* ``review``        – if set, downstream stages are blocked until a human approves this
                      stage's evidence (see ``fstk.evidence.approvals``).
"""
from __future__ import annotations

import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from fstk.config.profile import Profile
from fstk.core.errors import GateError, ManifestError, WorkflowError
from fstk.core.hashing import SCOPE_FULL, SCOPE_HEAD_TAIL, SCOPE_JSON, Fingerprint
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.manifest.registry import field_def
from fstk.manifest.store import ManifestStore

#: What a step mainly uses; each has its own limit per run (``limits.resources``, 1 unless set).
#: ``compute`` and ``gpu`` are heavy: one run at a time holds them (``engine.HEAVY``).
#: ``lineup`` (ADR 0033): getting captures ready takes 1–2 processor cores, so it runs beside another episode's heavy
#: step; one run at a time (``engine.PREPARING``).
#: ``side`` (ADR 0033): an episode's sound steps and check clips, beside its own picture steps.
RESOURCES = ("network", "prep", "lineup", "side", "compute", "gpu")


# ------------------------------------------------------------------------------ context
@dataclass
class StageContext:
    profile: Profile
    episode: EpisodeId
    store: ManifestStore
    actor: str
    cancel: threading.Event = field(default_factory=threading.Event)
    progress: Callable[[str, float | None], None] | None = None
    log_dir: Path | None = None
    tool_overrides: dict[str, Any] = field(default_factory=dict)
    #: Share of the step already done when this run began (a resumed step); sent with every report so the time
    #: left counts only this run's own pace. Set with ``resume_from``.
    start_fraction: float | None = None
    #: The step's previous run as the engine recorded it (status, inputs, plan_summary, started/finished), when it
    #: failed, was canceled or interrupted: lets a stage recognize and re-verify work that run already finished.
    previous: dict | None = None
    #: another episode is doing heavy work on this computer now: a step that may run beside it holds back
    beside_heavy: Callable[[], bool] = lambda: False
    #: frames per second for progress messages that count frames and give no speed of their own
    frame_rate: Any = None

    def resume_from(self, fraction: float, message: str = "") -> None:
        """This run continues earlier work: ``fraction`` of the step is already done. Reports it at once (the bar
        starts there, not at 0) with ``message`` saying what is being kept or checked."""
        self.start_fraction = min(max(float(fraction), 0.0), 1.0) if fraction > 0 else None
        if self.start_fraction is not None:
            self.report(self.start_fraction, message)

    @property
    def manifest(self) -> Manifest:
        return self.store.load()

    def root(self, name: str) -> Path:
        return self.profile.root(name, self.episode)

    def artifact_path(self, key: str, manifest: Manifest | None = None) -> Path:
        m = manifest or self.manifest
        spec = m.artifact(key)
        if not spec:
            raise GateError(f"{self.episode}: artifact {key!r} is not declared in the manifest")
        if "path" in spec:
            return Path(spec["path"])
        return self.root(spec["root"]) / spec["name"]

    def tool(self, name: str):
        """Tool adapters, overridable in tests (``tool_overrides``)."""
        if name in self.tool_overrides:
            return self.tool_overrides[name]
        if name == "ffmpeg":
            from fstk.tools.ffmpeg import FFmpeg

            return FFmpeg.from_profile(self.profile, log_dir=self.log_dir)
        if name == "orc":
            from fstk.tools.orc import Orc

            return Orc(self.profile.tool("orc"), log_dir=self.log_dir)
        if name == "archive":
            from fstk.tools.archive_http import ArchiveClient

            return ArchiveClient()
        if name == "sevenzip":
            from fstk.tools.sevenzip import SevenZip

            return SevenZip(self.profile.tool("sevenzip"))
        if name == "vapoursynth":
            from fstk.tools.vapoursynth import VapourSynth

            return VapourSynth.from_profile(self.profile, log_dir=self.log_dir)
        if name == "lddecode":
            from fstk.tools.lddecode import LdDecode

            return LdDecode.from_profile(self.profile, log_dir=self.log_dir)
        raise WorkflowError(f"unknown tool adapter {name!r}")

    def report(self, fraction: float | None = None, message: str = "", *, start: float | None = None,
               bytes_done: int | None = None, bytes_total: int | None = None, phase: str | None = None,
               file_progress: dict[str, Any] | None = None, size: int | None = None, way: str | None = None) -> None:
        """``start``: the share of the work already done when this run began (a resumed download). The time left
        is then worked out from what this run has done since, not from what was already on disk.

        ``bytes_done``/``bytes_total``/``phase`` (``fstk.core.rate``: move, check or wait): a step that moves bytes
        says how many, so the time left comes from its transfer rate (owner 2026-12-14). ``size``: the captures the step
        works on, said once at its start, so its time is compared with runs of that many (ADR 0037).
        ``way``: another way of doing the step, with times of its own ("few": only a few changed frames)."""
        from fstk.tools.process import pause_of

        pause_of(self.cancel).wait_while_paused(self.cancel)
        if start is None:
            start = self.start_fraction
        extra = {k: v for k, v in (("bytes_done", bytes_done), ("bytes_total", bytes_total), ("phase", phase), ("way", way),
                                   ("file_progress", file_progress), ("size", size))
                 if v is not None}
        if self.progress:
            if message:
                if self.frame_rate is None:
                    from fstk.core.framerate import FrameRateMeter

                    self.frame_rate = FrameRateMeter()
                message = self.frame_rate.annotate(message)
            if start is None and not extra:
                self.progress(message, fraction)
            else:
                self.progress(message, fraction, start=start, **extra)

    def check_cancel(self) -> None:
        from fstk.tools.process import pause_of

        pause_of(self.cancel).wait_while_paused(self.cancel)
        if self.cancel.is_set():
            raise WorkflowError("canceled by operator")


# ------------------------------------------------------------------------------ gates
@dataclass(frozen=True)
class GateResult:
    ok: bool
    name: str
    detail: str


class Requirement:
    name: str = "requirement"

    def check(self, ctx: StageContext, manifest: Manifest) -> GateResult:  # pragma: no cover
        raise NotImplementedError

    def describe(self) -> str:
        return self.name


@dataclass(frozen=True)
class ValueSet(Requirement):
    key: str

    def __post_init__(self) -> None:
        field_def(self.key)

    @property
    def name(self) -> str:  # type: ignore[override]
        return f"value:{self.key}"

    def check(self, ctx, manifest):
        ok = manifest.is_set(self.key)
        return GateResult(ok, self.name, "set" if ok else f"{self.key} is not measured/recorded yet")


@dataclass(frozen=True)
class ValueIs(Requirement):
    key: str
    expected: Any

    @property
    def name(self) -> str:  # type: ignore[override]
        return f"value:{self.key}=={self.expected!r}"

    def check(self, ctx, manifest):
        actual = manifest.get(self.key)
        ok = manifest.is_set(self.key) and actual == self.expected
        return GateResult(ok, self.name, "ok" if ok else f"{self.key} is {actual!r}")


@dataclass(frozen=True)
class ArtifactExists(Requirement):
    key: str

    @property
    def name(self) -> str:  # type: ignore[override]
        return f"artifact:{self.key}"

    def check(self, ctx, manifest):
        try:
            p = ctx.artifact_path(self.key, manifest)
        except GateError as exc:
            return GateResult(False, self.name, str(exc))
        ok = p.is_file() and p.stat().st_size > 0
        return GateResult(ok, self.name, str(p) if ok else f"missing or empty: {p}")


@dataclass(frozen=True)
class CapturesAtLeast(Requirement):
    count: int

    @property
    def name(self) -> str:  # type: ignore[override]
        return f"captures>={self.count}"

    def check(self, ctx, manifest):
        n = len(manifest.capture_labels)
        return GateResult(n >= self.count, self.name, f"{n} capture(s) inventoried")


@dataclass(frozen=True)
class Custom(Requirement):
    label: str
    func: Callable[[StageContext, Manifest], tuple[bool, str]]

    @property
    def name(self) -> str:  # type: ignore[override]
        return self.label

    def check(self, ctx, manifest):
        ok, detail = self.func(ctx, manifest)
        return GateResult(bool(ok), self.name, detail)


# ------------------------------------------------------------------------------ plan/output
@dataclass
class SpaceNeed:
    root: str
    planned_gib: float
    basis: str  # how the estimate was derived (must be defensible, never a prior episode's size)
    target: Path | None = None  # explicit folder (overrides the logical root), e.g. a download dir
    #: the folder the step writes its planned bytes into, when it is the step's own: the reservation then shrinks
    #: as that folder grows (``SpaceLedger.reserve``)
    grows_in: Path | None = None


@dataclass
class StepPlan:
    stage: str
    params: dict[str, Any]
    inputs: list[Path] = field(default_factory=list)
    outputs: list[Path] = field(default_factory=list)
    space: SpaceNeed | None = None
    summary: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    #: Fingerprint scope per input (large captures use head-tail)
    input_scope: dict[str, str] = field(default_factory=dict)
    #: Per-output fingerprint scope; outputs not listed use head+tail when ≥ LARGE_OUTPUT_BYTES.
    output_scope: dict[str, str] = field(default_factory=dict)
    #: Outputs the step writes when it can, and goes without otherwise (it records why): fingerprinted when
    #: present, never a reason for the step to fail when absent.
    optional_outputs: list[Path] = field(default_factory=list)

    def describe(self) -> str:
        lines = [f"{self.stage}: {self.summary}".rstrip(": ")]
        lines += [f"  in : {p}" for p in self.inputs]
        lines += [f"  out: {p}" for p in self.outputs]
        lines += [f"  out (if it can): {p}" for p in self.optional_outputs]
        if self.space:
            lines.append(f"  space: {self.space.planned_gib:.2f} GiB on '{self.space.root}' ({self.space.basis})")
        return "\n".join(lines)


@dataclass
class Measurement:
    key: str
    value: Any
    evidence: list[dict] = field(default_factory=list)
    note: str | None = None


@dataclass
class StepOutput:
    measurements: list[Measurement] = field(default_factory=list)
    artifacts: dict[str, dict[str, str]] = field(default_factory=dict)  # key -> {root,name}|{path}
    report: Path | None = None
    notes: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    #: Keys merged into manifest ``sources`` (only for stages declaring ``writes_sources``).
    sources_update: dict[str, Any] = field(default_factory=dict)
    #: For stages with a ``review``: False means every automatic check passed and the result is
    #: committed without waiting for a human (e.g. an auto-accepted DVD alignment).
    needs_review: bool = True
    #: Inputs the stage itself rewrote on purpose (e.g. a project upgraded to a newer form). The engine
    #: re-fingerprints them after a successful run, so the step is not stale because of its own write.
    rewrote_inputs: list[Path] = field(default_factory=list)

    def measure(self, key: str, value: Any, *, evidence: Iterable[Fingerprint | dict] = (),
                note: str | None = None) -> None:
        field_def(key).validate(value)
        ev = [e.to_dict() if isinstance(e, Fingerprint) else dict(e) for e in evidence]
        self.measurements.append(Measurement(key, value, ev, note))


def skips_reviews(profile) -> bool:
    """Settings › Processing › "Skip human reviews" is on (off unless the person turned it on; ADR 0031)."""
    return (getattr(profile, "ui", None) or {}).get("skip_reviews") is True


def carries_on(profile) -> bool:
    """The setting "Carry on while a review waits" (ADR 0034; on unless unticked)."""
    return (getattr(profile, "ui", None) or {}).get("carry_on", True) is not False


#: who made a choice the app took by itself because reviews are skipped
SKIPPED_BY = "FromStunToKill (reviews are skipped)"


# ------------------------------------------------------------------------------ stage base
class Stage:
    id: ClassVar[str] = ""
    title: ClassVar[str] = ""
    description: ClassVar[str] = ""
    requires: ClassVar[tuple[Requirement, ...]] = ()
    #: the tool adapters its work asks for (``ctx.tool``), also through helpers: looked at before a run starts. Every
    #: stage says so, "()" included (a test compares it with the code)
    tools: ClassVar[tuple[str, ...]] = ()
    writes: ClassVar[tuple[str, ...]] = ()
    writes_artifacts: ClassVar[tuple[str, ...]] = ()
    resource: ClassVar[str | None] = None
    review: ClassVar[str | None] = None  # review id; None = no human review required
    #: The run may work on from this stage's result while its review waits (ADR 0034).
    goes_on: ClassVar[bool] = True
    #: When the review applies, if not always (shown in the stage reference).
    review_when: ClassVar[str] = ""
    writes_sources: ClassVar[tuple[str, ...]] = ()  # manifest ``sources`` keys this stage may set

    #: A rejection of this stage's result is a wish that an earlier stage carries out: the work starts again there.
    redo_from: ClassVar[str] = ""
    #: It may run while the review of the named stage waits: it makes what that review shows.
    helps_review_of: ClassVar[str] = ""

    def review_evidence(self, outputs: list[Path]) -> list[Path]:
        """The files a decision is bound to, of those the step wrote."""
        return outputs

    @staticmethod
    def review_waived(outputs: list[Path]) -> str | None:
        """For a step already waiting for this stage's review: why it no longer needs one (a rule changed since it
        was held), or None. The engine then commits it as if approved, and says why."""
        return None

    def must_be_reviewed(self, outputs: list[Path]) -> str | None:
        """Why this result waits for a person even with "Skip human reviews" on: a check failed, which is an error and
        not a judgment. None: it may go on."""
        return None

    def __init_subclass__(cls, **kw) -> None:
        super().__init_subclass__(**kw)
        if not cls.id:
            return
        if cls.resource is not None and cls.resource not in RESOURCES:
            raise WorkflowError(f"stage {cls.id}: unknown resource {cls.resource!r}")
        for key in cls.writes:
            field_def(key)

    # -- gates
    def gates(self, ctx: StageContext, manifest: Manifest | None = None) -> list[GateResult]:
        m = manifest or ctx.manifest
        return [req.check(ctx, m) for req in self.requires]

    def assert_gates(self, ctx: StageContext, manifest: Manifest | None = None) -> None:
        failed = [g for g in self.gates(ctx, manifest) if not g.ok]
        if failed:
            raise GateError(f"{self.id}: prerequisites not met: " +
                            "; ".join(f"{g.name} ({g.detail})" for g in failed))

    # -- lifecycle (override)
    def plan(self, ctx: StageContext, params: dict[str, Any]) -> StepPlan:
        return StepPlan(self.id, dict(params))

    def run(self, ctx: StageContext, plan: StepPlan) -> StepOutput:  # pragma: no cover
        raise NotImplementedError

    def verify(self, ctx: StageContext, plan: StepPlan, output: StepOutput) -> list[str]:
        return []

    #: A new intake/delivery job may keep this stage's finished result from an earlier job (CP60). False for stages
    #: that fill in their own gaps whenever they are planned (retry failed downloads/decodes, redo a changed file):
    #: they are planned again, which is cheap because they skip what is already done.
    carry_over: bool = True
    #: its outputs are what the person keeps (the delivered file): a missing one is always made again, even when
    #: every step after it has passed (CP161: other steps' outputs count as no longer needed then)
    deliverable: bool = False

    def still_current(self, step_state: dict) -> str | None:
        """Why a passed step must run again although none of its recorded files changed (None: it is current).

        For results that later code knows to be incomplete (e.g. a master that still has frames a newer rule
        removes). Called by the engine for every passed step it would otherwise reuse."""
        return None

    def reads_artifacts(self, manifest) -> tuple[str, ...]:
        """Artifacts another step (or a person) may choose anew, that this stage reads as inputs. A finished result
        made from a file the manifest no longer names is redone (``input_replaced``)."""
        return ()

    def input_replaced(self, step_state: dict, manifest) -> str | None:
        """Why a passed step's result is out of date although its files are all unchanged: it was made from a file
        that has been replaced by another choice. Files are compared by their place in the episode's folder, so an
        episode moved to another drive or machine is not touched."""
        inputs = [str(fp.get("path", "")).replace("\\", "/") for fp in step_state.get("inputs") or []]
        if not inputs:
            return None
        for key in self.reads_artifacts(manifest):
            spec = manifest.artifact(key)
            if not spec:
                continue
            name = str(spec["name"] if spec.get("name") else Path(str(spec.get("path", ""))).name).replace("\\", "/")
            if name and not any(p == name or p.endswith("/" + name) for p in inputs):
                return f"another {key} was chosen since: {name}"
        return None

    # -- engine helpers
    def check_writes(self, output: StepOutput) -> None:
        illegal = [m.key for m in output.measurements if m.key not in self.writes]
        if illegal:
            raise ManifestError(f"stage {self.id} proposed undeclared manifest key(s) {illegal}")
        bad_art = [k for k in output.artifacts if k not in self.writes_artifacts]
        if bad_art:
            raise ManifestError(f"stage {self.id} proposed undeclared artifact key(s) {bad_art}")
        bad_src = [k for k in output.sources_update if k not in self.writes_sources]
        if bad_src:
            raise ManifestError(f"stage {self.id} proposed undeclared sources key(s) {bad_src}")


#: Stage outputs at least this large (stack masters, encodes) are fingerprinted by size + first and
#: last 8 MiB instead of a full hash, so resuming a job does not re-read tens of GB (owner decision
#: 2026-11-21). Inputs already worked this way where stages asked for it.
LARGE_OUTPUT_BYTES = 1024 ** 3


def output_scope_for(path: Path, explicit: dict[str, str]) -> str:
    if str(path) in explicit:
        return explicit[str(path)]
    size = Path(path).stat().st_size
    if size >= LARGE_OUTPUT_BYTES:
        return SCOPE_HEAD_TAIL
    return SCOPE_JSON if Path(path).suffix.lower() == ".json" else SCOPE_FULL


def input_scope_for(path: Path, explicit: dict[str, str]) -> str:
    """Step inputs: full hashes, except JSON reports (compared by content, time stamps ignored) and files of 1 GiB
    or more, which get size + head/tail like large outputs: a stage that did not name a scope for the 35 GB stack
    master (cadence) made every resume re-read all of it (PC-B 2026-11-24 16:36: 1 min 49 s of silence)."""
    if str(path) in explicit:
        return explicit[str(path)]
    if Path(path).suffix.lower() == ".json":
        return SCOPE_JSON
    try:
        if Path(path).stat().st_size >= LARGE_OUTPUT_BYTES:
            return SCOPE_HEAD_TAIL
    except OSError:
        pass
    return SCOPE_FULL


def fingerprint_paths(paths: Iterable[Path], scopes: dict[str, str] | None = None) -> list[dict]:
    scopes = scopes or {}
    return [Fingerprint.of(p, scope=scopes.get(str(p), SCOPE_FULL)).to_dict() for p in paths]


# ------------------------------------------------------------------------------ registry
REGISTRY: dict[str, type[Stage]] = {}


def register(cls: type[Stage]) -> type[Stage]:
    if not cls.id:
        raise WorkflowError(f"{cls.__name__} has no id")
    if cls.id in REGISTRY and REGISTRY[cls.id] is not cls:
        raise WorkflowError(f"duplicate stage id {cls.id!r}")
    REGISTRY[cls.id] = cls
    return cls


def get_stage(stage_id: str) -> Stage:
    try:
        return REGISTRY[stage_id]()
    except KeyError:
        raise WorkflowError(f"unknown stage {stage_id!r}; known: {', '.join(sorted(REGISTRY))}") from None


@dataclass(frozen=True)
class ApprovalCurrent(Requirement):
    """A named human review must be APPROVED and still bound to unchanged evidence."""

    review: str

    @property
    def name(self) -> str:  # type: ignore[override]
        return f"approval:{self.review}"

    def check(self, ctx, manifest):
        from fstk.evidence.approvals import ApprovalBook

        book = ApprovalBook(ctx.profile.episode_state_dir(ctx.episode) / "approvals")
        status = book.status(self.review, manifest=manifest)
        return GateResult(status.satisfied, self.name, f"{status.state} {'; '.join(status.reasons)}".strip())
