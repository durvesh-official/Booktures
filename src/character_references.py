import json

from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.schemas import Scene
from src.art_style import ArtStyle, DEFAULT_ART_STYLE

from src.image_generator import (
    generate_image,
    MODEL,
    WIDTH,
    HEIGHT
)

from src.storage_manager import (
    save_image,
    save_json,
    load_json,
    is_valid_png
)

from src.prompt_builder import character_appearance
from src.reference_manager import ReferenceSelection


DEFAULT_PORTRAIT_BUDGET = 4
DEFAULT_REFERENCE_LIMIT = 2

PORTRAIT_MANIFEST_VERSION = 1
PORTRAIT_RECIPE_VERSION = 2


class _PortraitRecord(BaseModel):
    """Persistent allocation of a character portrait."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    source_page: int = Field(ge=1)
    prompt: str = Field(min_length=1)


class _PortraitManifest(BaseModel):
    """Persistent portrait configuration and allocations."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    version: Literal[1] = PORTRAIT_MANIFEST_VERSION

    configuration: str = Field(
        pattern=r"^[0-9a-f]{64}$"
    )

    max_portraits: int = Field(ge=0)

    portraits: dict[str, _PortraitRecord] = Field(
        default_factory=dict
    )


class CharacterReferenceManager:
    """Create and persist isolated character portraits for a book."""

    def __init__(
        self,
        reference_dir: str | Path,
        max_portraits: int = DEFAULT_PORTRAIT_BUDGET,
        art_style: ArtStyle = DEFAULT_ART_STYLE
    ):

        if type(max_portraits) is not int or max_portraits < 0:

            raise ValueError("Invalid portrait budget")

        self._reference_dir = Path(reference_dir)

        self._manifest_path = (
            self._reference_dir / "portraits.json"
        )

        self._max_portraits = max_portraits
        self._art_style = art_style

        self._configuration = (
            self._configuration_fingerprint()
        )

        self._manifest = self._load_manifest()

        self._last_page = max(
            (
                record.source_page
                for record in self._manifest.portraits.values()
            ),
            default=0
        )

    def _configuration_fingerprint(self) -> str:
        """Identify the portrait generation configuration."""

        configuration = {
            "recipe_version": PORTRAIT_RECIPE_VERSION,
            "model": MODEL,
            "width": WIDTH,
            "height": HEIGHT,
            "art_style": self._art_style.to_prompt()
        }

        serialized = json.dumps(
            configuration,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":")
        )

        return sha256(
            serialized.encode("utf-8")
        ).hexdigest()

    def _load_manifest(self) -> _PortraitManifest:
        """Load and validate persistent portrait allocations."""

        if not self._manifest_path.exists():

            # Never silently reset an existing portrait budget.
            if any(
                self._reference_dir.glob("portrait_*.png")
            ):

                raise ValueError(
                    "Portrait manifest is missing while "
                    "cached portraits exist"
                )

            return _PortraitManifest(
                configuration=self._configuration,
                max_portraits=self._max_portraits
            )

        try:

            manifest = _PortraitManifest.model_validate(
                load_json(self._manifest_path)
            )

        except ValueError as error:

            raise ValueError(
                "Invalid portrait manifest"
            ) from error

        if (
            manifest.configuration != self._configuration
            or manifest.max_portraits != self._max_portraits
        ):

            raise ValueError(
                "Portrait cache configuration mismatch"
            )

        if len(manifest.portraits) > self._max_portraits:

            raise ValueError(
                "Invalid portrait manifest: budget exceeded"
            )

        for key, record in manifest.portraits.items():

            if not key or key != key.strip().casefold():

                raise ValueError(
                    "Invalid portrait manifest: character key"
                )

            if not record.prompt.strip():

                raise ValueError(
                    "Invalid portrait manifest: empty prompt"
                )

        return manifest

    def _build_portrait_prompt(
        self,
        name: str,
        appearance: str
    ) -> str:
        """Build an isolated character identity prompt."""

        return (
            f"Single isolated portrait of {name}. "
            f"Appearance: {appearance}. "
            "Close head-and-shoulders crop with recognizable facial features "
            "and relaxed neutral expression. Hands and torso outside the frame. "
            "One character against a plain neutral background, with only worn "
            "clothing and accessories visible. "
            "Wordless standalone artwork. "
            + self._art_style.to_prompt()
        )

    def _portrait_path(
        self,
        record: _PortraitRecord
    ) -> Path:
        """Derive a configuration-aware portrait cache path."""

        identity = (
            self._configuration
            + "\n"
            + record.prompt
        )

        fingerprint = sha256(
            identity.encode("utf-8")
        ).hexdigest()

        return self._reference_dir / (
            f"portrait_{record.source_page:05d}_"
            f"{fingerprint}.png"
        )

    def _reserve_portrait(
        self,
        key: str,
        name: str,
        appearance: str,
        page_number: int
    ) -> _PortraitRecord:
        """Persist an allocation before calling the image API."""

        if (
            len(self._manifest.portraits)
            >= self._max_portraits
        ):

            raise ValueError("Portrait budget exhausted")

        record = _PortraitRecord(
            source_page=page_number,
            prompt=self._build_portrait_prompt(
                name,
                appearance
            )
        )

        portraits = {
            **self._manifest.portraits,
            key: record
        }

        manifest = _PortraitManifest(
            configuration=self._configuration,
            max_portraits=self._max_portraits,
            portraits=portraits
        )

        save_json(
            manifest.model_dump(mode="json"),
            self._manifest_path
        )

        self._manifest = manifest

        return record

    def _ensure_portrait(
        self,
        record: _PortraitRecord
    ) -> Path:
        """Reuse a valid portrait or repair its cached image."""

        path = self._portrait_path(record)

        if not is_valid_png(path):

            image_bytes = generate_image(
                record.prompt
            )

            save_image(image_bytes, path)

            if not is_valid_png(path):

                raise RuntimeError(
                    "Generated portrait is invalid"
                )

        return path

    def prepare(
        self,
        scene: Scene,
        page_number: int
    ) -> ReferenceSelection:
        """Prepare portraits using only current and earlier knowledge."""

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

        # Prioritize existing character allocations.
        characters = sorted(
            scene.characters,
            key=lambda character: (
                character.name.strip().casefold()
                not in self._manifest.portraits
            )
        )

        for character in characters:

            if len(selected) >= DEFAULT_REFERENCE_LIMIT:

                break

            name = character.name.strip()
            key = name.casefold()
            appearance = character_appearance(character.appearance)

            if not key or key in seen:

                continue

            seen.add(key)

            record = self._manifest.portraits.get(key)

            if record is None:

                if (
                    len(self._manifest.portraits)
                    >= self._max_portraits
                ):

                    continue

                if (
                    not appearance
                    or appearance.lower() == "none"
                ):

                    continue

                record = self._reserve_portrait(
                    key,
                    name,
                    appearance,
                    page_number
                )

            if record.source_page > page_number:

                raise ValueError(
                    "Future-page portrait is not allowed"
                )

            path = self._ensure_portrait(record)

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
                "Use references for face, hair and recognizable identity only. "
                "Keep reference poses, props and backgrounds outside the scene."
            )

        return ReferenceSelection(
            paths=tuple(selected),
            instructions="\n".join(instructions)
        )
