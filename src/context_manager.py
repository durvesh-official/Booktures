import json

from src.schemas import MemoryUpdate


class ContextManager:
    """Maintain chronological narrative memory for one book."""

    def __init__(self):

        self._last_page = 0
        self._previous_page = ""
        self._summary = ""

        self._characters = {}
        self._locations = {}
        self._objects = {}

    def _require_next_page(self, page_number: int):

        expected = self._last_page + 1

        if page_number != expected:
            raise ValueError(
                f"Expected page {expected}, "
                f"received page {page_number}"
            )

    @staticmethod
    def _merge_records(existing, updates):
        """Merge new or changed entities by normalized name."""

        merged = existing.copy()
        seen = set()

        for record in updates:

            key = record.name.strip().casefold()

            if not key:
                raise ValueError("Entity name cannot be empty")

            if key in seen:
                raise ValueError(
                    f"Duplicate entity update: {record.name}"
                )

            seen.add(key)

            merged[key] = record.model_copy(deep=True)

        return merged

    def get_context(self, page_number: int) -> str:
        """Return narrative information known before this page."""

        self._require_next_page(page_number)

        context = {
            "through_page": self._last_page,

            "previous_page": self._previous_page,

            "summary": self._summary,

            "characters": [
                character.model_dump()
                for character in self._characters.values()
            ],

            "locations": [
                location.model_dump()
                for location in self._locations.values()
            ],

            "objects": [
                obj.model_dump()
                for obj in self._objects.values()
            ]
        }

        return json.dumps(
            context,
            ensure_ascii=False,
            indent=2
        )

    def advance(
        self,
        page_number: int,
        text: str,
        update: MemoryUpdate
    ) -> None:
        """Commit information learned through the current page."""

        self._require_next_page(page_number)

        characters = self._merge_records(
            self._characters,
            update.characters
        )

        locations = self._merge_records(
            self._locations,
            update.locations
        )

        objects = self._merge_records(
            self._objects,
            update.objects
        )

        self._characters = characters
        self._locations = locations
        self._objects = objects

        self._summary = update.summary
        self._previous_page = text
        self._last_page = page_number
