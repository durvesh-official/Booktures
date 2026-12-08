
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ArtStyle:
    """Booktures' hybrid Manga-Manhwa artistic configuration."""

    medium: str = (
        "Hand-inked coloured manga illustration blending traditional "
        "Japanese manga craftsmanship with refined manhwa colouring"
    )

    linework: str = (
        "Expressive tapered ink strokes, varied line weights, "
        "bold silhouettes, delicate cross-hatching, subtle screentones "
        "and purposeful black shadows"
    )

    colouring: str = (
        "Harmonious restrained colours, selective colour accents "
        "and defined cel shading, preserving the underlying ink work"
    )

    character_design: str = (
        "Distinctive stylized faces, consistent proportions, "
        "expressive eyes, natural gestures and meaningful expressions"
    )

    rendering: str = (
        "Organic hand-drawn textures, subtle paper grain, "
        "matte surfaces, deliberate detail and balanced negative space, "
        "non-photorealistic graphic novel aesthetic"
    )

    def to_prompt(self) -> str:
        """Build compact and consistent artistic instructions."""

        return ". ".join([
            self.medium,
            self.linework,
            self.colouring,
            self.character_design,
            self.rendering
        ]) + "."


DEFAULT_ART_STYLE = ArtStyle()
