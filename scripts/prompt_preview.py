from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.prompts import (  # noqa: E402
    COUNCIL_EXECUTION_MODE,
    PROMPT_CATALOG,
    build_council_architect_prompt,
    build_council_judge_prompt,
    build_council_product_owner_prompt,
    build_council_task_planner_prompt,
    build_council_user_advocate_prompt,
    build_idea_to_spec_prompt,
    build_prd_to_tech_plan_prompt,
    build_release_review_prompt,
    build_review_code_change_prompt,
    build_spec_to_tasks_prompt,
    build_task_to_coding_prompt_prompt,
    build_test_checklist_prompt,
)


def render_preview_document() -> str:
    council_role_payload = {"summary": "示例观点", "recommendation": "示例建议", "risks": [], "missing_information": []}
    council_task_payload = {
        "summary": "任务拆分示例",
        "recommendation": "先拆 3 个任务",
        "mvp_tasks": ["任务 1"],
        "risks": [],
        "missing_information": [],
    }

    previews = {
        "idea_to_spec": build_idea_to_spec_prompt("做一个支持个人开发闭环的工作台", "MEMORY BLOCK"),
        "prd_to_tech_plan": build_prd_to_tech_plan_prompt("# PRD\n\n## 背景\n\n需要支持个人闭环", "MEMORY BLOCK"),
        "spec_to_tasks": build_spec_to_tasks_prompt("# 技术方案\n\n## 推荐顺序\n1. 先做后端", "MEMORY BLOCK"),
        "task_to_coding_prompt": build_task_to_coding_prompt_prompt("新增历史回填入口", "MEMORY BLOCK", ["frontend/src/App.tsx"]),
        "review_code_change": build_review_code_change_prompt("新增历史回填入口", ["可以点击回填"], "diff --git a b"),
        "test_checklist": build_test_checklist_prompt("历史回填", "# PRD", "任务 1", "已完成历史回填入口", "MEMORY BLOCK"),
        "release_review": build_release_review_prompt("历史回填", "已完成入口", "补更多状态", "暂无", "继续沉淀", "测试通过", "审查通过", "MEMORY BLOCK"),
        "council_product_owner": build_council_product_owner_prompt("idea", "做一个支持议会裁决的工作台", "MEMORY BLOCK"),
        "council_user_advocate": build_council_user_advocate_prompt("idea", "做一个支持议会裁决的工作台", "MEMORY BLOCK"),
        "council_architect": build_council_architect_prompt("prd", "# PRD\n\n## 背景", "MEMORY BLOCK"),
        "council_task_planner": build_council_task_planner_prompt("tech_plan", "# 技术方案\n\n## 推荐顺序", "MEMORY BLOCK"),
        "council_judge": build_council_judge_prompt(
            "prd",
            "# PRD\n\n## 背景",
            "MEMORY BLOCK",
            council_role_payload,
            council_role_payload,
            council_role_payload,
            council_task_payload,
        ),
    }

    lines: list[str] = [
        "# Prompt Preview",
        "",
        f"当前 council 模式：`{COUNCIL_EXECUTION_MODE}`",
        "",
    ]

    for prompt_name, prompt_text in previews.items():
        meta = PROMPT_CATALOG[prompt_name]
        lines.extend(
            [
                f"## {prompt_name}",
                "",
                f"- scope: `{meta['scope']}`",
                f"- version: `{meta['version']}`",
                f"- change: {meta['change_note']}",
                "",
                "```text",
                prompt_text,
                "```",
                "",
            ]
        )

    return "\n".join(lines)


def main() -> None:
    output_path = REPO_ROOT / "docs" / "prompt-preview.md"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_preview_document(), encoding="utf-8")
    print(output_path)


if __name__ == "__main__":
    main()
