from __future__ import annotations

import re
from dataclasses import dataclass

from .history_store_common import (
    MEMORY_CATEGORIES,
    MEMORY_CATEGORY_LABELS,
    MEMORY_ITEM_STATUSES,
    MEMORY_SCOPE_VALUES,
    ProductMemoryItem,
    _dedupe_strings,
)


MEMORY_CONTEXT_MAX_ITEMS = 8
MEMORY_CONTEXT_MAX_CHARS = 6000


@dataclass(frozen=True)
class MemorySelection:
    context_markdown: str
    used_memory_ids: list[str]
    omissions: list[dict[str, str]]


class ProductMemoryStoreMixin:
    def list_memory_items(
        self,
        *,
        category: str | None = None,
        tag: str | None = None,
        status: str | None = "active",
        pinned: bool | None = None,
        scope: str | None = None,
        project_id: str | None = None,
    ) -> list[ProductMemoryItem]:
        # Push status filter to SQL; category/pinned/scope/tag live in JSON so filter in Python
        records = self.list_records(
            limit=500,
            record_type="product_memory",
            status=status if status else None,
        )
        items = [self._memory_item_from_record(record) for record in records]

        if category:
            items = [item for item in items if item.category == category]
        if pinned is not None:
            items = [item for item in items if item.pinned is pinned]
        if tag:
            needle = tag.strip().lower()
            items = [item for item in items if any(existing.lower() == needle for existing in item.tags)]
        if scope:
            items = [item for item in items if item.scope == scope]
        if project_id is not None:
            # global Memory 对所有项目可见；project Memory 只对匹配项目可见
            items = [
                item for item in items
                if item.scope == "global" or item.project_id == project_id
            ]

        return sorted(items, key=lambda item: (item.pinned, item.updated_at), reverse=True)

    def get_memory_item(self, item_id: str) -> ProductMemoryItem | None:
        record = self.get_record(item_id)
        if record is None or record.type != "product_memory":
            return None
        return self._memory_item_from_record(record)

    def create_memory_item(
        self,
        *,
        title: str,
        category: str,
        content: str,
        tags: list[str],
        source_type: str,
        source_record_id: str,
        pinned: bool = False,
        status: str = "active",
        scope: str = "global",
        project_id: str | None = None,
        merged_from_ids: list[str] | None = None,
    ) -> ProductMemoryItem:
        normalized_category = category if category in MEMORY_CATEGORIES else "product_positioning"
        normalized_tags = _dedupe_strings(tags)
        merged_ids = _dedupe_strings(merged_from_ids or [])
        normalized_scope = scope if scope in MEMORY_SCOPE_VALUES else "global"
        summary = self._memory_summary(title, content)

        record = self.save_record(
            record_type="product_memory",
            title=title.strip() or summary or "未命名记忆",
            summary=summary,
            source_input=content,
            generated_markdown=content,
            structured_data={
                "category": normalized_category,
                "content": content,
                "tags": normalized_tags,
                "source_type": source_type.strip() or "manual",
                "source_record_id": source_record_id.strip(),
                "pinned": pinned,
                "scope": normalized_scope,
                "project_id": project_id,
                "merged_from_ids": merged_ids,
            },
            product_memory=content,
            status=status,
        )
        return self._memory_item_from_record(record)

    def update_memory_item(
        self,
        item_id: str,
        *,
        title: str | None = None,
        category: str | None = None,
        content: str | None = None,
        tags: list[str] | None = None,
        source_type: str | None = None,
        source_record_id: str | None = None,
        pinned: bool | None = None,
        status: str | None = None,
        scope: str | None = None,
    ) -> ProductMemoryItem | None:
        current = self.get_memory_item(item_id)
        if current is None:
            return None

        updated_title = title.strip() if title is not None else current.title
        updated_category = category if category in MEMORY_CATEGORIES else current.category
        updated_content = content if content is not None else current.content
        updated_tags = _dedupe_strings(tags) if tags is not None else current.tags
        updated_source_type = source_type.strip() if source_type is not None else current.source_type
        updated_source_record_id = (
            source_record_id.strip() if source_record_id is not None else current.source_record_id
        )
        updated_pinned = current.pinned if pinned is None else pinned
        updated_status = status if status in MEMORY_ITEM_STATUSES else current.status
        updated_scope = scope if scope in MEMORY_SCOPE_VALUES else current.scope
        updated_summary = self._memory_summary(updated_title, updated_content)

        record = self.update_record(
            item_id,
            title=updated_title,
            summary=updated_summary,
            source_input=updated_content,
            generated_markdown=updated_content,
            structured_data={
                "category": updated_category,
                "content": updated_content,
                "tags": updated_tags,
                "source_type": updated_source_type,
                "source_record_id": updated_source_record_id,
                "pinned": updated_pinned,
                "scope": updated_scope,
                "project_id": current.project_id,
                "merged_from_ids": current.merged_from_ids,
            },
            product_memory=updated_content,
            status=updated_status,
        )
        if record is None:
            return None
        return self._memory_item_from_record(record)

    def append_to_memory_item(
        self,
        item_id: str,
        *,
        content: str,
        tags: list[str] | None = None,
        source_type: str | None = None,
        source_record_id: str | None = None,
    ) -> ProductMemoryItem | None:
        current = self.get_memory_item(item_id)
        if current is None:
            return None

        combined = current.content.strip()
        addition = content.strip()
        if combined and addition:
            combined = f"{combined}\n\n{addition}"
        elif addition:
            combined = addition

        updated_tags = _dedupe_strings([*current.tags, *(tags or [])])
        updated_source_type = source_type.strip() if source_type else current.source_type
        updated_source_record_id = source_record_id.strip() if source_record_id else current.source_record_id
        return self.update_memory_item(
            item_id,
            content=combined,
            tags=updated_tags,
            source_type=updated_source_type,
            source_record_id=updated_source_record_id,
        )

    def archive_memory_item(self, item_id: str) -> ProductMemoryItem | None:
        return self.update_memory_item(item_id, status="archived")

    def delete_memory_item(self, item_id: str) -> None:
        self.delete_record(item_id)

    def merge_memory_items(
        self,
        item_ids: list[str],
        *,
        title: str,
        category: str,
        tags: list[str],
        pinned: bool,
    ) -> ProductMemoryItem:
        items = [item for item in (self.get_memory_item(item_id) for item_id in item_ids) if item is not None]
        if len(items) < 2:
            raise ValueError("at least two memory items are required for merge")

        merged_content = "\n\n".join(
            f"## {item.title}\n{item.content.strip()}".strip() for item in items if item.content.strip()
        )
        merged_tags = _dedupe_strings([*tags, *[tag for item in items for tag in item.tags]])
        merged_from_ids = _dedupe_strings(
            [item.id for item in items] + [source_id for item in items for source_id in item.merged_from_ids]
        )

        created = self.create_memory_item(
            title=title.strip() or f"合并记忆 {items[0].title}",
            category=category,
            content=merged_content,
            tags=merged_tags,
            source_type="merged",
            source_record_id=items[0].source_record_id,
            pinned=pinned,
            merged_from_ids=merged_from_ids,
        )

        for item in items:
            self.archive_memory_item(item.id)

        return created

    def find_conflicts(
        self,
        *,
        category: str,
        tags: list[str],
        source_record_id: str,
        title: str = "",
    ) -> list[ProductMemoryItem]:
        """Rule-based conflict detection: same category, overlapping tags, or same source record."""
        active = self.list_memory_items(status="active")
        conflicts: list[ProductMemoryItem] = []
        tag_set = {t.lower() for t in tags if t.strip()}
        seen_ids: set[str] = set()

        for item in active:
            if item.id in seen_ids:
                continue
            reasons = []
            if item.category == category:
                reasons.append("category")
            if tag_set and {t.lower() for t in item.tags} & tag_set:
                reasons.append("tags")
            if source_record_id and item.source_record_id == source_record_id:
                reasons.append("source")
            if title.strip() and item.title.strip() and (
                item.title.strip().lower() == title.strip().lower()
                or item.title.strip().lower() in title.strip().lower()
                or title.strip().lower() in item.title.strip().lower()
            ):
                reasons.append("title")
            if reasons:
                conflicts.append(item)
                seen_ids.add(item.id)

        return conflicts

    def build_memory_context(self, project_id: str | None = None) -> str:
        items = self.list_memory_items(status="active", project_id=project_id)
        return self._build_context_markdown(items)

    def select_memory_context(
        self,
        *,
        input_text: str,
        project_id: str | None = None,
        category: str | None = None,
        max_items: int = MEMORY_CONTEXT_MAX_ITEMS,
        max_chars: int = MEMORY_CONTEXT_MAX_CHARS,
    ) -> MemorySelection:
        """Select visible active Memory with deterministic, inspectable ranking."""
        visible_items = self.list_memory_items(status="active", project_id=project_id)
        if not visible_items:
            return MemorySelection(context_markdown="", used_memory_ids=[], omissions=[])

        query_tokens = self._memory_tokens(input_text)
        category_token = (category or "").strip().lower()

        def score(item: ProductMemoryItem) -> tuple[int, int, str]:
            title_tokens = self._memory_tokens(item.title)
            content_tokens = self._memory_tokens(item.content)
            tag_tokens = {tag.lower() for tag in item.tags}
            overlap = len(query_tokens & (title_tokens | content_tokens | tag_tokens))
            tag_overlap = len(query_tokens & tag_tokens)
            category_match = int(bool(category_token and item.category.lower() == category_token))
            return (
                (100000 if item.pinned else 0) + category_match * 1000 + tag_overlap * 100 + overlap * 10,
                int(item.pinned),
                item.updated_at,
            )

        ranked = sorted(visible_items, key=score, reverse=True)
        pinned_count = sum(1 for item in ranked if item.pinned)
        non_pinned_limit = max(0, max_items - pinned_count)
        used: list[ProductMemoryItem] = []
        omissions: list[dict[str, str]] = []
        blocks: list[str] = []
        current_chars = len("# Product Memory")
        non_pinned_used = 0

        for item in ranked:
            if not item.pinned and non_pinned_used >= non_pinned_limit:
                omissions.append({"id": item.id, "title": item.title, "reason": "item_limit"})
                continue

            block = self._memory_context_block(item)
            block_chars = len(block) + 2
            if not item.pinned and current_chars + block_chars > max_chars:
                omissions.append({"id": item.id, "title": item.title, "reason": "character_limit"})
                continue

            # Pinned items are never silently truncated. Keeping a durable
            # constraint visible is preferable to discarding it without notice.
            blocks.append(block)
            used.append(item)
            current_chars += block_chars
            if not item.pinned:
                non_pinned_used += 1

        return MemorySelection(
            context_markdown="# Product Memory\n\n" + "\n\n".join(blocks) if blocks else "",
            used_memory_ids=[item.id for item in used],
            omissions=omissions,
        )

    @staticmethod
    def _memory_tokens(value: str) -> set[str]:
        return {
            token.lower()
            for token in re.findall(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]{2,}", value)
            if len(token.strip()) >= 2
        }

    @staticmethod
    def _memory_context_block(item: ProductMemoryItem) -> str:
        category_label = MEMORY_CATEGORY_LABELS.get(item.category, item.category)
        lines = [f"## [{category_label}] {item.title}", item.content.strip()]
        if item.tags:
            lines.append(f"Tags: {', '.join(item.tags)}")
        if item.source_type or item.source_record_id:
            source_note = f"Source: {item.source_type}"
            if item.source_record_id:
                source_note += f" ({item.source_record_id})"
            lines.append(source_note)
        return "\n".join(part for part in lines if part)

    @staticmethod
    def _build_context_markdown(items: list[ProductMemoryItem]) -> str:
        if not items:
            return ""

        blocks: list[str] = []
        for item in items:
            category_label = MEMORY_CATEGORY_LABELS.get(item.category, item.category)
            lines = [f"## [{category_label}] {item.title}", item.content.strip()]
            if item.tags:
                lines.append(f"Tags: {', '.join(item.tags)}")
            if item.source_type or item.source_record_id:
                source_note = f"来源: {item.source_type}"
                if item.source_record_id:
                    source_note += f" ({item.source_record_id})"
                lines.append(source_note)
            blocks.append("\n".join(part for part in lines if part))

        return "# Product Memory\n\n" + "\n\n".join(blocks)
