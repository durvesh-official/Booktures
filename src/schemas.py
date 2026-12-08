from pydantic import BaseModel, ConfigDict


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
