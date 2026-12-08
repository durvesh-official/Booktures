from src.schemas import Scene
from src.art_style import ArtStyle, DEFAULT_ART_STYLE

def build_prompt(
    scene: Scene,
    context: str = ""
) -> str:
    """Convert a validated scene into a visual prompt.

    Context, if supplied, must contain only relevant
    visual continuity details.
    """

    sections = []

    if scene.visual_focus:
        sections.append(
            f"Main scene: {scene.visual_focus}"
        )

    if scene.characters:

        characters = []

        for character in scene.characters:

            description = character.name

            if character.appearance and character.appearance.strip().lower() != "none":
                description += f" ({character.appearance})"

            characters.append(description)

        sections.append(
            "Characters: " + "; ".join(characters)
        )

    if scene.location:
        sections.append(
            f"Setting: {scene.location}"
        )

    if scene.objects:
        sections.append(
            "Objects: " + ", ".join(scene.objects)
        )

    if scene.actions:
        sections.append(
            "Actions: " + ", ".join(scene.actions)
        )

    if scene.atmosphere:
        sections.append(
            f"Atmosphere: {scene.atmosphere}"
        )

    if context.strip():
        sections.append(
            f"Visual continuity: {context.strip()}"
        )

    if not sections:
        raise ValueError("Scene contains no visual information")

    sections.append(
        "Detailed book illustration, cinematic composition, "
        "consistent character appearances, atmospheric lighting, "
        "high visual clarity, no text, no watermark"
    )

    return ". ".join(sections) + "."



def build_contextual_prompt(
    scene: Scene,
    art_style: ArtStyle = DEFAULT_ART_STYLE
) -> str:
    """Build an artistic prompt from a context-aware scene."""

    sections = []

    if scene.visual_focus.strip():
        sections.append(
            f"Main scene: {scene.visual_focus.strip()}"
        )

    characters = []

    for character in scene.characters:

        description = character.name.strip()
        appearance = character.appearance.strip()

        if appearance and appearance.lower() != "none":
            description += f" ({appearance})"

        characters.append(description)

    if characters:
        sections.append(
            "Characters: " + "; ".join(characters)
        )

    if scene.location.strip():
        sections.append(
            f"Environment: {scene.location.strip()}"
        )

    if scene.objects:
        sections.append(
            "Visible objects: " + ", ".join(scene.objects)
        )

    if scene.actions:
        sections.append(
            "Actions: " + "; ".join(scene.actions)
        )

    if scene.atmosphere.strip():
        sections.append(
            f"Atmosphere: {scene.atmosphere.strip()}"
        )

    if not sections:
        raise ValueError("Scene contains no visual information")

    sections.append(
        "Artistic style: " + art_style.to_prompt()
    )

    sections.append(
        "Composition: Single full-page narrative illustration, "
        "clear focal point, purposeful framing, expressive body "
        "language, balanced foreground and background, "
        "lighting that supports the story"
    )

    sections.append(
        "Wordless standalone book illustration with uninterrupted "
        "artwork. Depict each listed individual character once. "
        "Express dialogue through gestures and facial expressions "
        "rather than speech bubbles. "
        "No lettering, watermarks or panel borders."
    )

    return "\n".join(sections)
