from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Character(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    name: str
    appearance: str


class Scene(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    characters: list[Character]
    location: str
    objects: list[str]
    actions: list[str]
    atmosphere: str
    visual_focus: str


class GroundedScene(Scene):
    """A scene accompanied by a verbatim current-page anchor."""

    selected_excerpt: str


class LocationMemory(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    name: str
    description: str


class ObjectMemory(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    name: str
    description: str
    holder: str
    location: str
    state: str


class MemoryUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    summary: str
    characters: list[Character]
    locations: list[LocationMemory]
    objects: list[ObjectMemory]


class ContextualScene(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    scene: Scene
    memory_update: MemoryUpdate


class HolderLocation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    holder: str
    location: str


FrameTime = Literal["main_timeline", "dramatized_flashback", "reported_background"]


class ObjectEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str
    excerpt: str


class AnalysisIssue(BaseModel):
    """A semantic finding recorded without retaining unsupported claims."""

    model_config = ConfigDict(extra="forbid", strict=True)

    scope: Literal["scene", "illustration", "character", "location", "object", "holder"]
    code: Literal[
        "invalid_evidence", "previous_page_evidence", "invalid_identity",
        "duplicate_identity", "invalid_movement", "missing_memory", "conflicting_skip",
        "missing_skip_reason", "uncertain_continuity", "empty_visual_focus",
    ]
    entity: str = ""


class ContextSnapshot(MemoryUpdate):
    """Complete serializable narrative memory state."""

    through_page: int = Field(ge=0)
    previous_page: str
    uncertain_objects: list[str] = Field(default_factory=list)


class PageAnalysis(BaseModel):
    """Narrative analysis with optional illustration eligibility."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    frame_time: FrameTime | None = None
    scene: GroundedScene | Scene | None
    object_coverage: list[ObjectEvidence] = Field(default_factory=list)
    memory_update: MemoryUpdate | None
    skip_reason: str | None
    holder_locations: list[HolderLocation] = Field(default_factory=list)
    issues: list[AnalysisIssue] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_analysis(self):

        if self.scene is not None:

            if self.memory_update is None:

                raise ValueError(
                    "Illustratable scene requires a memory update"
                )

            if self.skip_reason is not None:

                raise ValueError(
                    "Illustratable scene cannot have a skip reason"
                )

            if not self.scene.visual_focus.strip():

                raise ValueError(
                    "Scene requires a meaningful visual focus"
                )

        elif (
            not self.skip_reason
            or not self.skip_reason.strip()
        ):

            raise ValueError(
                "Skipped illustration requires a reason"
            )

        seen_holders = set()
        for movement in self.holder_locations:
            key = movement.holder.strip().casefold()
            if not key or not movement.location.strip() or key in seen_holders:
                raise ValueError("Invalid or duplicate holder movement")
            if self.memory_update is None:
                raise ValueError("Holder movement requires a memory update")
            seen_holders.add(key)

        # Validate entity updates before expensive image generation.
        if self.memory_update is not None:

            groups = (
                self.memory_update.characters,
                self.memory_update.locations,
                self.memory_update.objects
            )

            for records in groups:

                seen = set()

                for record in records:

                    key = record.name.strip().casefold()

                    if not key or key in seen:

                        raise ValueError(
                            "Invalid or duplicate memory entity"
                        )

                    seen.add(key)

        return self
