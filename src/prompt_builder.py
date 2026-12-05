from src.schemas import Scene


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
