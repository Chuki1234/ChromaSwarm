"""One full Creative run (B1 -> B12) for the report: time per step, and every AI call the pipeline makes
(role, model, prompt size, images, output budget). The AI account is out of credit (402), so each call is
recorded and then fails the way a refused call does: the pipeline falls back to its rules, as it does today.
Nothing is sent to any provider."""
import asyncio, json, sys, time
from pathlib import Path

sys.path.insert(0, "tests")
from chromaswarm.agents import llm

CALLS: list[dict] = []
STEP = {"now": "B1"}


def fake_complete_json(self, system, user, images=None, max_tokens=1500):
    CALLS.append({"step": STEP["now"], "model": self.model, "system_chars": len(system), "user_chars": len(user),
                  "images": len(images or []), "max_tokens": max_tokens})
    raise llm.LLMError("measure-only: not sent")


llm.OpenAICompatChat.complete_json = fake_complete_json
llm.openrouter_catalogue = lambda base_url: {}  # no network for the catalogue either

ENV = {"CHROMASWARM_LLM_MODEL": "qwen/qwen3.8-flash", "CHROMASWARM_LLM_MODEL_CODE": "qwen/qwen3-coder-next",
       "CHROMASWARM_LLM_MODEL_VISION": "qwen/qwen3.8-flash", "CHROMASWARM_LLM_BASE_URL": "https://openrouter.ai/api/v1",
       "CHROMASWARM_LLM_API_KEY": "measure-only"}

from chromaswarm.build.runtime import LocalBuildRuntime
from chromaswarm.state_machine.graph import Deps, PipelineRunner
from chromaswarm.agents.llm_consultant import LLMConsultant
from chromaswarm.agents.brief import build_brief_reader
from chromaswarm.developer.copywriter import build_copywriter
from chromaswarm.developer.photo_bot import build_photo_bot
from chromaswarm.developer.stylist import build_stylist
from chromaswarm.qa.section_eye import build_section_eye
from chromaswarm.design.reference_vision import build_screenshot_reader
from test_build import drive

root = Path(sys.argv[1])
FORM = {"items": "Sourdough nguyên cám 85k\nBánh mì hoa cúc | 120.000đ | bơ Pháp, nướng mỗi sáng\nCroissant bơ | 35k\nBánh kem bắp | 280k | đặt trước 1 ngày",
        "contact": "45 Lê Đình Dương, Hải Châu, Đà Nẵng · 6h30–20h · zalo 0905 111 222 · banh@nhamay.vn",
        "social": "facebook.com/bepnhamay", "bank": "Vietcombank | 0123456789 | Nguyen Van A",
        "policy": "Giao hàng | Nội thành Đà Nẵng giao trong ngày, phí theo khoảng cách"}
ANS = ["mình mở tiệm bánh tên Bếp Nhà Mây ở Đà Nẵng, bán bánh mì sourdough với bánh ngọt, muốn có web để khách đặt bánh online",
       "landing", "warm-organic", "flat", "catalog", "màu nâu như vỏ bánh mì nướng, nền kem sáng", "balanced",
       "dân văn phòng với mấy mẹ bỉm sữa 25-40 tuổi, xem bằng điện thoại là chính, muốn họ bấm đặt bánh",
       {"assets": [], "references": [], "content": FORM, "done": True}, {"approve": True}]


async def go():
    build = LocalBuildRuntime(root / "ws", headed=False)
    cfg = llm.LLMConfig.from_env(ENV)
    deps = Deps(artifacts_root=root, build=build, consultant=LLMConsultant(llm.OpenAICompatChat(cfg)),
                copywriter=build_copywriter(ENV), photo_bot=build_photo_bot(ENV), brief_reader=build_brief_reader(ENV),
                stylist=build_stylist(ENV), section_eye=build_section_eye(ENV), screenshot_reader=build_screenshot_reader(ENV))
    runner = PipelineRunner(deps)
    marks = []
    t0 = time.monotonic()

    async def progress(snap):
        p = snap["pipeline"]
        if p and p.step.value != STEP["now"]:
            STEP["now"] = p.step.value
            marks.append((p.step.value, round(time.monotonic() - t0, 1)))

    try:
        snap = await drive(runner, "report", ANS, progress)
        p = snap["pipeline"]
        total = round(time.monotonic() - t0, 1)
        out = {"total_s": total, "steps": marks, "step": p.step.value, "qa_passed": p.qa_passed,
               "qa_failures": [str(f) for f in p.qa_failures], "sections": p.sections_planned, "url": p.preview_url,
               "calls": CALLS}
        (root / "report.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
        print("DONE", total, p.step.value, p.qa_passed, len(CALLS), flush=True)
        await asyncio.sleep(1500)
    finally:
        await build.close_all()

asyncio.run(go())
