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
