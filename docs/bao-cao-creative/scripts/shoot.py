import asyncio, sys, json
from playwright.async_api import async_playwright
OUT = sys.argv[1]; URL = sys.argv[2]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for w, h in [(1440, 900), (1024, 768), (375, 812)]:
            pg = await b.new_page(viewport={"width": w, "height": h})
            await pg.goto(URL); await pg.wait_for_load_state("networkidle")
            await pg.evaluate("window.scrollTo(0, document.body.scrollHeight)"); await pg.wait_for_timeout(1500)
            await pg.evaluate("window.scrollTo(0, 0)"); await pg.wait_for_timeout(500)
            await pg.screenshot(path=f"{OUT}/trang-chu-{w}.jpg", full_page=True, quality=70, type="jpeg")
            info = await pg.evaluate("""() => ({overflow: document.documentElement.scrollWidth - innerWidth, height: document.body.scrollHeight,
              title: document.title, desc: document.querySelector('meta[name=description]')?.content})""")
            print(w, json.dumps(info, ensure_ascii=False))
            await pg.close()
        await b.close()
asyncio.run(main())
