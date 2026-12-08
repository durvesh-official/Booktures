from hashlib import sha256
from pathlib import Path

from PIL import Image

from src.schemas import Scene
from src.art_style import ArtStyle, DEFAULT_ART_STYLE
from src.image_generator import generate_image
from src.storage_manager import save_image
from src.reference_manager import ReferenceSelection


DEFAULT_PORTRAIT_BUDGET = 4
DEFAULT_REFERENCE_LIMIT = 2


class CharacterReferenceManager:
    """Create and reuse isolated character portraits for a book."""

    def __init__(
        self,
        reference_dir: str | Path,
        max_portraits: int = DEFAULT_PORTRAIT_BUDGET,
        art_style: ArtStyle = DEFAULT_ART_STYLE
    ):

        if max_portraits < 0:
            raise ValueError("Invalid portrait budget")

        self._reference_dir = Path(reference_dir)
        self._max_portraits = max_portraits
        self._art_style = art_style

        self._portraits: dict[str, Path] = {}

        self._last_page = 0

    @staticmethod
    def _valid_cached_image(path: Path) -> bool:

        if not path.is_file():
            return False

        try:
            with Image.open(path) as image:
                image.verify()

            return True

        except (OSError, ValueError):
            return False

    def _create_portrait(
        self,
        name: str,
        appearance: str,
        page_number: int
    ) -> Path:

        prompt = (
            f"Single isolated portrait of {name}. "
            f"Appearance: {appearance}. "
            "Head and upper-body character reference, "
            "recognizable facial features, relaxed neutral pose, "
            "plain neutral background, one character only. "
            "Focus on physical identity rather than possessions. "
            "Wordless standalone artwork. "
            + self._art_style.to_prompt()
        )

        # Include the prompt and source page in the cache identity.
        fingerprint = sha256(
            prompt.encode("utf-8")
        ).hexdigest()[:16]

        path = self._reference_dir / (
            f"portrait_{page_number:05d}_{fingerprint}.png"
        )

        if not self._valid_cached_image(path):

            image_bytes = generate_image(prompt)

            save_image(image_bytes, path)

        return path

    def prepare(
        self,
        scene: Scene,
        page_number: int
    ) -> ReferenceSelection:
        """Prepare relevant portraits using only the current scene."""

        if page_number < 1:
            raise ValueError("Invalid page number")

        if page_number < self._last_page:
            raise ValueError(
                "Pages must be processed sequentially"
            )

        self._last_page = page_number

        selected: list[Path] = []
        instructions: list[str] = []
        seen: set[str] = set()

        # Prioritize existing portraits over new generations.
        characters = sorted(
            scene.characters,
            key=lambda character: (
                character.name.strip().casefold()
                not in self._portraits
            )
        )

        for character in characters:

            if len(selected) >= DEFAULT_REFERENCE_LIMIT:
                break

            name = character.name.strip()
            key = name.casefold()
            appearance = character.appearance.strip()

            if not key or key in seen:
                continue

            seen.add(key)

            if key not in self._portraits:

                if len(self._portraits) >= self._max_portraits:
                    continue

                if not appearance or appearance.lower() == "none":
                    continue

                self._portraits[key] = self._create_portrait(
                    name,
                    appearance,
                    page_number
                )

            path = self._portraits[key]

            index = len(selected)

            selected.append(path)

            instructions.append(
                f"Reference image {index} depicts {name}. "
                "Preserve this character's recognizable identity."
            )

        if instructions:

            instructions.append(
                "Depict each listed individual character once. "
                "Create new poses and composition. "
                "The current scene determines appearance changes, "
                "clothing, objects, actions and environment. "
                "Use references for character identity and "
                "illustrative appearance only."
            )

        return ReferenceSelection(
            paths=tuple(selected),
            instructions="\n".join(instructions)
        )
