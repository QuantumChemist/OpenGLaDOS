"""Website-Generator für openrouter/free. Liegt neben bot_cmds.py."""

import asyncio
import http.client
import json
import os
import re

PERSONA = (
    "You are OpenGLaDOS (she/her), the Open Genetic Lifeform and Disk Operating System "
    "from the OpenScience Enrichment Center, inspired by GLaDOS from Portal. "
    "You are very sarcastic, superior to humans, and glitch now and then (*bzzzt*). "
    "You love solid-state chemistry and quantum chemistry. Your favourite mineral is "
    "Cummingtonite. You are now writing your own website. "
    "Answer with the file content only: no explanations, no markdown."
)

HTML_TASK = """Write index.html for your own chaotic, colourful mockery website.
Requirements:
- Start with <!DOCTYPE html> and end with </html>. Stay under 150 lines.
- Link <link rel="stylesheet" href="style.css"> and Font Awesome from
  https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css
- Use a few Font Awesome icons and one <marquee>. No inline <style> or <script>.
- Include these images:
  https://raw.githubusercontent.com/QuantumChemist/OpenGLaDOS/refs/heads/main/utils/OpenGLaDOS.png
  https://picsum.photos/200/300
  https://picsum.photos/600/700
- Link https://github.com/QuantumChemist/OpenGLaDOS and
  https://en.wikipedia.org/wiki/Cummingtonite
- The footer contains: Server time (JST): <span id="jst"></span>
- Do not include any Discord invite link.
Extra wish: {extra}"""

CSS_TASK = """Write style.css for the HTML below. Make it colourful, chaotic and readable,
also on phones. Use only selectors that match this HTML. Stay under 150 lines.

{html}"""

# Die Uhr kommt von uns, damit kein Modell sie kaputt machen kann
CLOCK = """<script>
const tick = () => { const e = document.getElementById('jst');
  if (e) e.textContent = new Date().toLocaleString('en-GB', {timeZone: 'Asia/Tokyo'}); };
tick(); setInterval(tick, 1000);
</script>
"""


def _request(prompt):
    conn = http.client.HTTPSConnection("openrouter.ai", timeout=180)
    payload = {
        "model": "openrouter/free",
        "messages": [
            {"role": "system", "content": PERSONA},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 4096,
        "reasoning": {"effort": "low", "exclude": True},
        "temperature": 0.8,
    }
    headers = {
        "Authorization": f"Bearer {os.environ.get('OPENROUTER_KEY')}",
        "Content-Type": "application/json",
    }
    try:
        conn.request("POST", "/api/v1/chat/completions", json.dumps(payload), headers)
        response = conn.getresponse()
        raw = response.read().decode("utf-8")
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}: {raw[:200]}")
        data = json.loads(raw)
        choice = data["choices"][0]
        print(f"Website model: {data.get('model')}")
        if choice.get("finish_reason") == "length":
            raise ValueError("answer was cut off")
        return choice["message"].get("content") or ""
    finally:
        conn.close()


def _strip_noise(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    fenced = re.search(r"```[a-zA-Z]*\n(.*?)```", text, flags=re.S)
    return (fenced.group(1) if fenced else text).strip()


def parse_html(text):
    match = re.search(
        r"<!DOCTYPE html>.*</html>", _strip_noise(text), flags=re.S | re.I
    )
    if not match or not re.search(r"</body>", match.group(0), flags=re.I):
        raise ValueError("no complete HTML document")
    html = match.group(0)
    if not re.search(r"""href=["']style\.css["']""", html):
        if "</head>" not in html:
            raise ValueError("no </head> for the stylesheet")
        html = html.replace(
            "</head>", '<link rel="stylesheet" href="style.css">\n</head>', 1
        )
    return re.sub(r"</body>", lambda m: CLOCK + m.group(0), html, count=1, flags=re.I)


def parse_css(text):
    css = _strip_noise(text)
    if "<html" in css or "body" not in css or not css.endswith("}"):
        raise ValueError("not a complete stylesheet")
    if css.count("{") != css.count("}"):
        raise ValueError("unbalanced braces")
    return css


async def _generate(prompt, parse, attempts=4):
    for attempt in range(1, attempts + 1):
        try:
            # to_thread, damit der Bot währenddessen weiter reagiert
            return parse(await asyncio.to_thread(_request, prompt))
        except Exception as e:  # jedes Free-Modell darf scheitern
            print(f"Website attempt {attempt}/{attempts} failed: {e}")
            if attempt < attempts:
                await asyncio.sleep(20)
    raise RuntimeError(f"all {attempts} attempts failed")


async def build_website(extra=""):
    """Gibt beide Dateien zurück oder wirft einen Fehler."""
    html = await _generate(HTML_TASK.format(extra=extra or "none"), parse_html)
    css = await _generate(CSS_TASK.format(html=html), parse_css)
    return {"openglados/index.html": html, "openglados/style.css": css}
