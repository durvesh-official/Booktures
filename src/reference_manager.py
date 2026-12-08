from dataclasses import dataclass
from pathlib import Path

from src.schemas import Scene
from src.image_generator import MAX_REFERENCE_IMAGES


DEFAULT_REFERENCE_LIMIT = 2


@dataclass(frozen=True, slots=True)
class VisualReference:
    """An image and its narrative origin."""

    path: Path
    source_page: int


@dataclass(frozen=True, slots=True)
class ReferenceSelection:
    """Selected images and their corresponding prompt instructions."""

    paths: tuple[Path, ...]
    instructions: str

    def load_images(self) -> tuple[bytes, ...]:
        return tuple(path.read_bytes() for path in self.paths)


class ReferenceManager:
    """Manage reusable visual references for a single book."""

    def __init__(self):

        self._style: VisualReference | None = None

        self._characters: dict[
            str, list[VisualReference]
        ] = {}

    @staticmethod
    def _make_reference(
        path: str | Path,
        source_page: int
    ) -> VisualReference:

        if source_page < 1:
            raise ValueError("Invalid reference source page")

        return VisualReference(
            path=Path(path).resolve(),
            source_page=source_page
        )

    def register_style(
        self,
        path: str | Path,
        source_page: int
    ) -> None:

        self._style = self._make_reference(
            path,
            source_page
        )

    def register_character(
        self,
        name: str,
        path: str | Path,
        source_page: int
    ) -> None:

        key = name.strip().casefold()

        if not key:
            raise ValueError("Character name cannot be empty")

        reference = self._make_reference(
            path,
            source_page
        )

        references = self._characters.setdefault(key, [])

        if reference not in references:
            references.append(reference)

    def select(
        self,
        scene: Scene,
        page_number: int,
        max_references: int = DEFAULT_REFERENCE_LIMIT
    ) -> ReferenceSelection:
        """Select relevant references without future-page leakage."""

        if page_number < 1:
            raise ValueError("Invalid page number")

        if not 1 <= max_references <= MAX_REFERENCE_IMAGES:
            raise ValueError("Invalid reference limit")

        selected: dict[Path, list[str]] = {}

        def add_reference(
            reference: VisualReference,
            instruction: str
        ) -> None:

            if reference.source_page >= page_number:
                return

            if (
                reference.path not in selected
                and len(selected) >= max_references
            ):
                return

            selected.setdefault(
                reference.path, []
            ).append(instruction)

        # Preserve the artistic identity.
        if self._style is not None:

            add_reference(
                self._style,
                "Use the ink linework, shading, textures "
                "and colouring techniques as the artistic reference"
            )

        # Select references for characters in this scene.
        for character in scene.characters:

            key = character.name.strip().casefold()

            available = [
                reference
                for reference in self._characters.get(key, [])
                if reference.source_page < page_number
            ]

            if not available:
                continue

            reference = max(
                available,
                key=lambda item: item.source_page
            )

            add_reference(
                reference,
                f"Preserve the recognizable visual identity "
                f"of {character.name}"
            )

        instructions = []

        for index, roles in enumerate(selected.values()):

            instructions.append(
                f"Reference image {index}: "
                + "; ".join(roles)
                + "."
            )

        if instructions:

            instructions.append(
                "Follow the current scene for characters, clothing, "
                "objects, actions, setting and composition. "
                "Use references only for their assigned visual roles."
            )

        return ReferenceSelection(
            paths=tuple(selected.keys()),
            instructions="\n".join(instructions)
        )
