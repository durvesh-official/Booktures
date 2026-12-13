
import json
import re

from collections.abc import Sequence

from src.schemas import ContextSnapshot, HolderLocation, MemoryUpdate


MAX_CONTEXT_CHARS = 16000
MAX_PREVIOUS_PAGE_CHARS = 3500
MAX_SUMMARY_CHARS = 2500


class ContextManager:
    """Maintain chronological narrative memory for one book."""

    def __init__(self):

        self._last_page = 0
        self._previous_page = ""
        self._summary = ""

        self._characters = {}
        self._locations = {}
        self._objects = {}
        self._uncertain_objects = set()

    def _require_next_page(self, page_number: int):

        expected = self._last_page + 1

        if page_number != expected:

            raise ValueError(
                f"Expected page {expected}, "
                f"received page {page_number}"
            )

    @staticmethod
    def _merge_records(existing, updates):
        """Merge entities and maintain update recency."""

        merged = existing.copy()
        seen = set()

        for record in updates:

            key = record.name.strip().casefold()

            if not key:

                raise ValueError(
                    "Entity name cannot be empty"
                )

            if key in seen:

                raise ValueError(
                    f"Duplicate entity update: {record.name}"
                )

            seen.add(key)

            # Move updated records to the end.
            merged.pop(key, None)

            merged[key] = record.model_copy(deep=True)

        return merged

    @staticmethod
    def _serialize(data) -> str:
        """Serialize compact JSON for efficient LLM input."""

        return json.dumps(
            data,
            ensure_ascii=False,
            separators=(",", ":")
        )

    @classmethod
    def _clip_text(
        cls,
        text: str,
        limit: int,
        *,
        keep_end: bool = False
    ) -> str:
        """Limit serialized text size, including JSON escaping."""

        size = min(len(text), limit)

        while size > 0:

            clipped = (
                text[-size:]
                if keep_end
                else text[:size]
            )

            if len(cls._serialize(clipped)) <= limit:

                return clipped

            size //= 2

        return ""

    @staticmethod
    def _is_mentioned(
        name: str,
        normalized_text: str
    ) -> bool:
        """Match an entity name without partial-word matches."""

        pattern = (
            r"(?<!\w)"
            + re.escape(name)
            + r"(?!\w)"
        )

        return re.search(
            pattern,
            normalized_text
        ) is not None

    def _rank_entities(
        self,
        current_text: str,
        previous_text: str
    ):
        """Prioritize relevant and recently updated entities."""

        current_text = current_text.casefold()
        previous_text = previous_text.casefold()

        mentioned_holders = {
            name for name in self._characters
            if self._is_mentioned(name, current_text)
        }
        candidates = []

        groups = {
            "characters": self._characters,
            "locations": self._locations,
            "objects": self._objects
        }

        for category, records in groups.items():

            # Newest or most recently updated records first.
            for recency, (name, record) in enumerate(
                reversed(records.items())
            ):
                if category == "objects" and name in self._uncertain_objects:
                    continue

                if self._is_mentioned(name, current_text):

                    priority = 0

                elif (
                    category == "objects"
                    and record.holder.strip().casefold() in mentioned_holders
                ):
                    priority = 1
                elif self._is_mentioned(name, previous_text):
                    priority = 2
                else:
                    priority = 3
                candidates.append(
                    (
                        priority,
                        recency,
                        category,
                        record
                    )
                )

        candidates.sort(
            key=lambda item: (item[0], item[1])
        )

        return candidates

    def get_context(
        self,
        page_number: int,
        *,
        current_text: str = ""
    ) -> str:
        """Return bounded narrative context before this page."""

        self._require_next_page(page_number)

        previous_page = self._clip_text(
            self._previous_page,
            MAX_PREVIOUS_PAGE_CHARS,
            keep_end=True
        )

        summary = self._clip_text(
            "" if self._uncertain_objects else self._summary,
            MAX_SUMMARY_CHARS
        )

        context = {
            "through_page": self._last_page,
            "previous_page": previous_page,
            "summary": summary,
            "characters": [],
            "locations": [],
            "objects": []
        }

        remaining = (
            MAX_CONTEXT_CHARS
            - len(self._serialize(context))
        )
        if self._uncertain_objects:
            context["uncertain_objects"] = []
            remaining -= len(',"uncertain_objects":[]')
            names = sorted(
                self._uncertain_objects,
                key=lambda name: (not self._is_mentioned(name, current_text.casefold()), name),
            )
            for name in names:
                cost = len(self._serialize(name)) + bool(context["uncertain_objects"])
                if cost <= remaining:
                    context["uncertain_objects"].append(name)
                    remaining -= cost

        candidates = self._rank_entities(
            current_text,
            previous_page
        )

        for _, _, category, record in candidates:

            data = record.model_dump(mode="json")

            cost = len(self._serialize(data))

            if context[category]:

                # Account for the separating JSON comma.
                cost += 1

            if cost > remaining:

                continue

            context[category].append(data)

            remaining -= cost

        return self._serialize(context)

    def advance(
        self,
        page_number: int,
        text: str,
        update: MemoryUpdate,
        *,
        holder_locations: Sequence[HolderLocation] = (),
        uncertain_objects: Sequence[str] = (),
        uncertain_holders: Sequence[str] = (),
        preserve_summary: bool = False,
    ) -> None:
        """Commit narrative information through this page."""

        self._require_next_page(page_number)

        characters = self._merge_records(
            self._characters,
            update.characters
        )

        locations = self._merge_records(
            self._locations,
            update.locations
        )

        objects = self._merge_records(self._objects, update.objects)
        explicit = {item.name.strip().casefold() for item in update.objects}
        uncertain = self._uncertain_objects - explicit
        blocked_holders = {name.strip().casefold() for name in uncertain_holders if name.strip()}
        uncertain.update(
            key for key, item in self._objects.items()
            if key not in explicit and item.holder.strip().casefold() in blocked_holders
        )
        uncertain.update(name.strip().casefold() for name in uncertain_objects if name.strip())
        movements = {
            movement.holder.strip().casefold(): movement.location.strip()
            for movement in holder_locations
            if movement.holder.strip() and movement.location.strip()
        }
        if movements:
            for key, item in self._objects.items():
                if key in explicit or key in uncertain or item.state.strip().casefold() in {
                    "abandoned", "lost", "destroyed",
                }:
                    continue
                location = movements.get(item.holder.strip().casefold())
                if location and location != item.location:
                    objects[key] = item.model_copy(update={"location": location})

        self._characters = characters
        self._locations = locations
        self._objects = objects
        self._uncertain_objects = uncertain

        if not preserve_summary:
            self._summary = update.summary
        self._previous_page = text
        self._last_page = page_number

    def skip_page(self, page_number: int) -> None:
        """Advance past a non-narrative page without losing memory."""

        self._require_next_page(page_number)

        self._last_page = page_number

    def snapshot(self) -> dict:
        """Export complete narrative memory for checkpointing."""

        state = ContextSnapshot(
            through_page=self._last_page,
            previous_page=self._previous_page,
            summary=self._summary,
            characters=list(self._characters.values()),
            locations=list(self._locations.values()),
            objects=list(self._objects.values()),
            uncertain_objects=sorted(self._uncertain_objects),
        )

        return state.model_dump(mode="json")

    @classmethod
    def from_snapshot(cls, snapshot: dict):
        """Restore narrative memory from a validated snapshot."""

        state = ContextSnapshot.model_validate(snapshot)

        if state.through_page == 0 and (
            state.previous_page
            or state.summary
            or state.characters
            or state.locations
            or state.objects
            or state.uncertain_objects
        ):

            raise ValueError(
                "Initial context cannot contain narrative memory"
            )

        manager = cls()

        manager._characters = cls._merge_records(
            {},
            state.characters
        )

        manager._locations = cls._merge_records(
            {},
            state.locations
        )

        manager._objects = cls._merge_records(
            {},
            state.objects
        )
        keys = {name.strip().casefold() for name in state.uncertain_objects}
        if "" in keys or len(keys) != len(state.uncertain_objects):
            raise ValueError("Invalid uncertain object identities in checkpoint")
        manager._uncertain_objects = keys

        manager._last_page = state.through_page
        manager._previous_page = state.previous_page
        manager._summary = state.summary

        return manager
