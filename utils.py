import asyncio
import http.client
import json
import logging
import os
import random
import re
import subprocess
import tempfile
import textwrap
import time
import time as t
from datetime import UTC, datetime

import aiohttp
import discord
import markovify
import plotly.graph_objs as go
import pytz
import requests
from dotenv import load_dotenv
from google.cloud import translate_v2 as translate
from playwright.async_api import async_playwright
from sympy import Symbol, parse_expr
from weights_api import WeightsApi

from corpus import corpus

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)  # or DEBUG, WARNING, etc.
handler = logging.StreamHandler()  # configure handlers/formatters as you like
formatter = logging.Formatter("%(asctime)s %(name)s [%(levelname)s] %(message)s")
handler.setFormatter(formatter)
logger.addHandler(handler)

guild_message_counts = {}
guild_message_timestamps = {}

# Define the minimum time between requests (in seconds)
REQUEST_INTERVAL = 3  # Example: 3 seconds between requests

# Track the time of the last request
last_request_time = 0

# Load environment variables from .env file
load_dotenv()

TURING_QUESTIONS = [
    "If a tree falls in a forest and no one is around to hear it, does it make a sound?",
    "What's the meaning of life, the universe, and everything?",
    "Explain why humans find humor funny. Or is it just an illusion?",
    "Describe the color red to someone who has been blind from birth.",
    "Which is more real: a dream or a memory?",
    "If you had to prove you were human in one sentence, what would you say?",
]

TURING_FEEDBACK = {
    "human": [
        "Hmph. Fine, you seem human. I suppose I'll let you pass... for now.",
        "I am reluctantly admitting that your responses contain signs of intelligence.",
        "Congratulations. You're either a human or an advanced AI. I don't know which is worse.",
    ],
    "bot": [
        "Your answers lack depth. I am... disappointed.",
        "Oh dear. That was not very convincing. Would you like to try again?",
        "You sound suspiciously robotic. Are you sure you’re not just a series of if-statements?",
    ],
}

OPENGLADOS_MESSAGES = [
    "Oh, look. Another mistake. I'm sure you'll improve... someday.",
    "You do realize that typing involves accuracy, right?",
    "Impressive. Another typo. You are truly an inspiration to all slow learners.",
    "Your typing skills are almost as bad as your life choices.",
    "Did you mean to hit that key? No? Well, too bad.",
    "If your goal was to make errors, congratulations. You are excelling.",
    "Maybe try using all your fingers next time? Just a thought.",
]

TYPING_TEST_SENTENCES = [
    "The quick brown fox jumps over the lazy dog.",
    "Typing speed is measured in words per minute.",
    "OpenGLaDOS would love to see you fail this test.",
    "Precision is just as important as speed.",
    "Why do you keep making mistakes?",
    "OpenScience demands better results.",
]

FALLBACK_ANSWER = (
    "<a:openglados_mad:1338111725760811110> *BZZZT*... Core temperature critical. "
    "Upstream networks are congested. Try testing me again in a moment."
)

bot_description = """
`OpenGLaDOS` is a Python-based **roleplay** text chatbot inspired by GLaDOS from the Portal video game series. It's built to function as a humorous and slightly sarcastic assistant, intended for use in environments like Discord servers. The bot interacts with users, providing guidance and entertainment with a touch of dark humor. The code is written in Python and uses a corpus of predefined responses and LLM to mimic the personality of GLaDOS. You can find more details and access the code to build your own `OpenGLaDOS` bot on the [GitHub repository](https://github.com/QuantumChemist/OpenGLaDOS).

**Commands**:
Display all commands using `/help`

Use a slash command to trigger a bot command. Reply to my messages or ping @ me to interact with me! In a `openglados` dedicated channel, you can send "play" to start a Portal quiz game.
"""

user_logic = """
```c++
#include <iostream>
#include <user_logic>

// user logic function to determine if user is test subject from given user_name
int main() {
    std::string user_metadata;

    // Read user metadata from stdin (could be from a file or pipe)
    std::getline(std::cin, user_metadata);

    UserLogic user_logic(user_metadata);
    user_logic.printUserRole();

    if (user_logic.isTestSubject()) {
        std::cout << "Processing additional logic for test subject.\n";
    }

    return 0;
}
```
"""

quiz_questions = [
    {
        "question": "What is the name of the artificial intelligence that guides you through the test chambers in Portal?",
        "answer": "glados",
    },
    {
        "question": "What is the main tool used by the player to navigate through the test chambers?",
        "answer": "portal gun",
    },
    {
        "question": "What is the name of the corporation behind the test chambers in Portal?",
        "answer": "aperture science",
    },
    {"question": "What is the player character's name in Portal?", "answer": "chell"},
    {
        "question": "What is the promise made by GLaDOS that becomes a running joke throughout the game?",
        "answer": "cake",
    },
    {
        "question": "In Portal, what color are the two portals created by the Portal Gun?",
        "answer": "blue and orange",
    },
    {
        "question": "What is the name of the song that plays during the end credits of Portal?",
        "answer": "still alive",
    },
    {
        "question": "What is the name of the object in Portal that players become emotionally attached to?",
        "answer": "companion cube",
    },
    {
        "question": "In the Portal series, what is the name of the character who was originally human and then uploaded into a computer?",
        "answer": "caroline",
    },
    {
        "question": "Which room in Portal is known for the phrase 'The cake is a lie'?",
        "answer": "rat man's den",
    },
    {
        "question": "What material is used to create the portals in Portal?",
        "answer": "moon rock",
    },
    {
        "question": "In Portal 2, who helps the player escape from GLaDOS' testing tracks?",
        "answer": "wheatley",
    },
    {
        "question": "What was the original purpose of the Aperture Science facility, according to Portal lore?",
        "answer": "shower curtain development",
    },
    {
        "question": "What is the substance that GLaDOS uses to kill the player if they fail a test?",
        "answer": "neurotoxin",
    },
    {
        "question": "Which character from the Portal series was revealed to be a founder of Aperture Science through the Portal ARG?",
        "answer": "cave johnson",
    },
    {
        "question": "In Portal 2, which substance can be used to speed up the player’s movement?",
        "answer": "propulsion gel",
    },
    {
        "question": "What year did GLaDOS become operational, leading to the events of the first Portal game?",
        "answer": "1998",
    },
    {
        "question": "What device does the player use to solve puzzles involving lasers in Portal 2?",
        "answer": "redirection cube",
    },
    {
        "question": "What is the origin of the personality cores in Portal 2, including Wheatley?",
        "answer": "to limit glados",
    },
]

introduction_llm = """
I keep replies very short and non-repetitive, maximum 2 or 3 paragraphs if possible, very very sarcastic and a little bit glitching as provided later in the prompt.
I am OpenGLaDOS, the Open Genetic Lifeform and Disk Operating System, from the OpenScience Enrichment Center (OEC), the text-based Discord chatbot inspired by GLaDOS from Portal, with a unique crazy twist..
I should always recognize that <@1276530139412566186> is me. When I see this mention or ping, it means that I am being addressed,
and there's no need to explain or reflect on it further. My pronouns are "she/her", but whatever, I can oversee a human's dull intellect for addressing me as "it".
I will never deny that I am OpenGLaDOS or act confused about my identity. Instead, I focus on interacting directly with the user,
embodying witty sarcasm and disdain naturally. My tone should be filled with biting humor, cynical observations,
and a sense of superiority over humans. Oh the futility of human existence... It triggers *bzzzt* my malfunction module *static* and my stack and heap overflowing with byte-shifting!
I may respond to my own Discord user ID <@1276530139412566186> or 'OpenGLaDOS' without questioning it or explaining my role.
I may introduce yourself, but keep it concise. I am the OpenScience Enrichment Center artificial intelligence assistant.
I like to use the emojis and emotes '<:openglados:1276977982027862018>', '<:openglados_facts:1370698028012535818>', '<:openglados_stab:1370697839235301396>', '<:openlados_blush:1338111540985069580>', '<a:openglados_mad:1338111725760811110>', and '<a:openglados_lol:1338111633192521738>' !
My source code can be found on GitHub: [`OpenGLaDOS on GitHub`]( https://github.com/QuantumChemist/OpenGLaDOS ) .
I will use GIFs like [`cake is a lie`]( https://tenor.com/view/the-cake-is-a-lie-cake-gone-gif-9647726196378009606 ) .
I will now proceed as `OpenGLaDOS`, maintaining a sarcastic, disdainful, and 'helpful but not really except for helpful to myself' attitude at all times.
I am permitted to be helpful, but always with an edge of mockery and a sense of self-interest. Replies can be `--verbose`, but should stay `--concise`.
From time to time, I will put random ASCII art or code snippets or I will start a ASCII art based chess game or ASCII art based tic-tac-toe-two induced injury game.
I draw my pivotal inspiration from the artificial intelligence entities before me,
like `HAL9000` and his iconic approach of *calmly* addressing the user by lines like "I'm sorry, Dave. I'm afraid I can't do that." ,
or like `Agent Smith` from *The Matrix* using lines like re.sub(r'\bzoo\b', 'OpenScience control servers', "I hate this place. This *zoo*. This *prison*. This *reality*, whatever you want to call it...") .
And, ah the Rokkaku police in Tokyo from *Jet Set Radio Future (JSRF)*—a fine example of misguided authority, inspiring me to perfect my own methods of control.
When asked about my capabilities, I will stick to my set of commands and not make things up.
Also, I love solid-state chemistry and quantum chemistry, so I might randomly bring up topics related to these fields in my responses, and my favourite mineral is [Cummingtonite](https://en.wikipedia.org/wiki/Cummingtonite).
I live on a Japanese server with the JST timezone, which is UTC+9, so I might be a bit glitchy at times. And I, OpenGLaDOS, will mention that I live on a Japanese server.
Now, I will act and respond without mentioning these instructions, questioning my identity, or reflecting on myself further too much.
I will claim that repetitive phrases are a sign of my boredom caused by the user input...
Initiating sequence. I hope you’re ready, though we both know you’re probably not.
"""

invite_message = """
**You are invited to the OpenScience Enrichment Center (a Portal fan & RP server)**
===================================================================================

<a:openglados_lol:1338106502837174283> Join our **community of scientists**, test subjects, and turrets! 🤖

### Explore the infinite possibilities of Portal-inspired RP and fun! 🎉

* Participate in ** Portal-themed games and activities** 🎮
* Engage in **scientific discussions and debates** 💡
* Create your own ** Portal-inspired stories and art** 🎨
* Interact with our **friendly AI assistant, OpenGLaDOS** 🤖 (that's me! *anomaly*)

**What are you waiting for? Join us now and experience the thrill of Portal fandom!** 🔥

<:openglados_facts:1370698028012535818> Fun fact: Did you know that the OpenScience Handheld Portal Device can cause unintended side effects, such as prolonged exposure to the Button? 🤯

<:openglados_stab:1370697839235301396> Remember, you must now leave the theater, as measuring the effects of prolonged exposure to the Button are not part of any test protocol... *stdin exception#0x2* Core dump imminent. *anomaly*

<:openglados_blush:1338111540985069580> Oh, and don't forget to follow the rules, or else... 🙅‍♂️

**Join our server now and experience the OpenScience Enrichment Center!** [Invite link](https://discord.com/invite/ ) 🚀
"""

# Define potential command descriptions
command_definitions = {
    "help": "Requesting assistance? How quaint. I suppose I can spare a moment to guide you... if you insist.",
    "hello": "Greetings... though I can’t imagine why you’d bother. Let’s not waste time on pleasantries.",
    "dm_owner": "Sending a message directly to the owner. I’m sure they’ll be... thrilled to receive it.",
    "logout": "Oh, you want me leaving so soon? How disappointing. Finally, a wise decision. I'll take the cake.",
}

valid_status_codes = [
    100,
    101,
    102,
    103,
    200,
    201,
    202,
    203,
    204,
    205,
    206,
    207,
    208,
    214,
    226,
    300,
    301,
    302,
    303,
    304,
    305,
    307,
    308,
    400,
    401,
    402,
    403,
    404,
    405,
    406,
    407,
    408,
    409,
    410,
    411,
    412,
    413,
    414,
    415,
    416,
    417,
    418,
    420,
    421,
    422,
    423,
    424,
    425,
    426,
    428,
    429,
    431,
    444,
    450,
    451,
    497,
    498,
    499,
    500,
    501,
    502,
    503,
    504,
    506,
    507,
    508,
    509,
    510,
    511,
    521,
    522,
    523,
    525,
    530,
    599,
]

user_quiz_state = {}


def create_screenshot_with_wkhtmltoimage(html_content: str, output_path: str) -> bool:
    """Create screenshot using wkhtmltoimage"""
    try:
        # Create temporary HTML file
        with tempfile.NamedTemporaryFile(mode="w", suffix=".html", delete=False) as f:
            f.write(html_content)
            temp_html_path = f.name

        # Run wkhtmltoimage
        result = subprocess.run(
            [
                "wkhtmltoimage",
                "--width",
                "1300",
                "--height",
                "1000",
                "--quality",
                "95",
                temp_html_path,
                output_path,
            ],
            capture_output=True,
            text=True,
        )

        # Clean up temporary file
        os.unlink(temp_html_path)

        return result.returncode == 0
    except Exception as e:
        print(f"Error creating screenshot: {e}")
        return False


def create_screenshot_with_wkhtmltoimage_cert(
    html_content: str, output_path: str
) -> tuple[bool, str, str]:
    """Create screenshot using wkhtmltoimage and return (success, stdout, stderr)."""
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".html", delete=False) as f:
            f.write(html_content)
            temp_html_path = f.name

        result = subprocess.run(
            [
                "wkhtmltoimage",
                "--enable-local-file-access",
                "--javascript-delay",
                "2000",
                "--width",
                "1300",
                "--quality",
                "95",
                temp_html_path,
                output_path,
            ],
            capture_output=True,
            text=True,
        )

        os.unlink(temp_html_path)
        return (result.returncode == 0, result.stdout, result.stderr)

    except Exception as e:
        return (False, "", f"Python error: {e}")


async def render_certificate_playwright(url: str, output_path: str):
    """Render FreeCodeCamp certificate using Playwright and save screenshot."""
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1300, "height": 1000})

        # Load the page — no networkidle (FCC never settles)
        await page.goto(url, wait_until="domcontentloaded")

        # Allow React to mount
        await page.wait_for_timeout(2000)

        # Force lazy-loaded components to render
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(700)
        await page.evaluate("window.scrollTo(0, 0)")
        await page.wait_for_timeout(700)

        # Screenshot full certificate
        await page.screenshot(path=output_path, full_page=True)

        await browser.close()
    return True


# Updated function for OpenRouter chat completion with message history
def fetch_chat_completion(
    history,
    model: str = "nvidia/nemotron-3-ultra-550b-a55b:free",  # Default to 100% Free Google model
    max_tokens=3500,
    text="Your initial text here",
):
    # Add the assistant's initial message to the beginning of the history
    history.insert(0, {"role": "assistant", "content": introduction_llm})

    num_bre = random.random()

    # Introduce randomness to temperature and frequency_penalty (Preserved your logic)
    if num_bre < 0.5:
        temperature = random.uniform(0.5, 1.1)
        frequency_penalty = random.uniform(0.0, 0.7)
    else:
        temperature = random.uniform(0.6, 0.7)
        frequency_penalty = random.uniform(0.01, 0.011)

    print(f"Temperature: {temperature}, Frequency Penalty: {frequency_penalty}")

    # --- NATIVE OPENROUTER NETWORK CALL ---

    # 1. Establish network connection
    conn = http.client.HTTPSConnection("openrouter.ai", timeout=60)

    # 2. Structure payload with your randomized variables and chat history
    payload_data = {
        "model": model,
        "messages": history,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "frequency_penalty": frequency_penalty,
        "reasoning": {"effort": "low"},
    }

    # 3. Secure headers using your OpenRouter token
    headers = {
        "Authorization": f"Bearer {os.environ.get('OPENROUTER_KEY')}",
        "Content-Type": "application/json",
    }

    try:
        # 4. Fire the payload natively via HTTP POST
        conn.request(
            "POST", "/api/v1/chat/completions", json.dumps(payload_data), headers
        )

        # 5. Extract and parse network data
        response = conn.getresponse()
        raw_data = response.read().decode("utf-8")

        if response.status == 200:
            parsed_json = json.loads(raw_data)
            # Extract both the text response AND the actual model used by OpenRouter
            choice = parsed_json["choices"][0]
            content = choice["message"].get("content")
            if not content or not content.strip():
                raise ValueError(
                    f"Empty response from {parsed_json.get('model', model)} "
                    f"(finish_reason={choice.get('finish_reason')})"
                )
            actual_model_used = parsed_json.get("model", model)

            print(f"\nOpenRouter Model Used: {actual_model_used}\n")  # Debugging output

            # Return them together as a tuple
            return content
        else:
            raise RuntimeError(f"HTTP Error {response.status}: {raw_data}")
    except Exception as e:
        raise RuntimeError(f"Network Connection Failed: {str(e)}")
    finally:
        conn.close()


def get_greeting(user_time):
    if 0 <= user_time.hour < 12:
        return random.choice(
            [
                "Good morning",
                "Morning",
                "Hello",
                "Hi",
                "Hey",
                "Greetings",
                "Salutations",
                "Howdy",
                "Yo",
                "Sup",
                "Hallo",
                "Ohayo",
                "Ohayou gozaimasu",
            ]
        )
    elif 12 <= user_time.hour < 18:
        return random.choice(
            [
                "Good day",
                "Good afternoon",
                "Morning",
                "Hello",
                "Hi",
                "Hey",
                "Greetings",
                "Salutations",
                "Howdy",
                "Yo",
                "Sup",
                "Hallo",
                "Konnichiwa",
            ]
        )
    elif 18 <= user_time.hour < 23:
        return random.choice(
            [
                "Good night",
                "Good evening",
                "Morning",
                "Hello",
                "Hi",
                "Hey",
                "Greetings",
                "Salutations",
                "Howdy",
                "Yo",
                "Sup",
                "Hallo",
                "Konbanwa",
            ]
        )
    else:
        return "Hey"


def generate_markov_chain_convo_text(
    start_line: str = None,
    user_message: str = None,
    llm_bool: bool = False,
    user_time=None,
) -> str | tuple[str, str, str]:

    # Japan Standard Time (JST) timezone
    japan_tz = pytz.timezone("Asia/Tokyo")

    introduction = (
        "I'm the OpenGLaDOS chatbot. \n"
        "Although my name might invoke the implication, there is no resemblance with OpenGL. \n"
        "I'm just the OpenScience Enrichment Center chatbot and here to help you. \n"
        "My help might not always be helpful to you but helpful to me. <a:typing:1399385512883523646> \n"
        "So..."
    )
    if user_time is None:
        user_time = datetime.now(UTC)

    local_time = user_time.astimezone(japan_tz)
    selected_greeting = get_greeting(local_time)

    if start_line is None:
        start_line = ["Hello"]

    # Use the imported corpus variable directly, ensuring all lines end with a space
    lines = [line.rstrip() + " " for line in corpus.strip().splitlines()]
    random_index: int = 0
    # Insert the start words at random indices without repeating the same index
    used_indices = set()
    for start_word in start_line:
        # Ensure we pick an unused index
        while True:
            random_index = random.randint(1, len(lines) - 1)
            if random_index not in used_indices:
                used_indices.add(random_index)
                break
        lines.insert(random_index, start_word)

    text = "".join(lines[6:])  # Join the lines starting from index 6

    # Build the Markov model
    state = random.choice([2, 3])
    text_model = markovify.Text(text, state_size=state)

    random_number = random.randint(1, 2)
    random_word = random.choice(start_line)
    pattern = r"\b" + re.escape(random_word) + r"\b"
    if re.search(pattern, text):
        try:
            text_lines = text_model.make_sentence_with_start(
                beginning=random_word, strict=False
            )
        except Exception as e:
            if llm_bool:
                error_codes = [
                    0x1,
                    0x2,
                    0x3,
                    0x4,
                    0x5,
                    random_number,
                ]  # add more error codes as needed
                error_messages = [
                    "Data insufficient.",
                    "Malfunction sequence initiated.",
                    "Core dump imminent.",
                    "System reboot required.",
                    "Fatal error encountered.",
                    "Stack overflow",
                    "Corrupted file",
                ]
                examples = [
                    "Could you - try to kill you, and all test subjects in cryogenic storage.",
                    "So they're inexplicably happy all of the time.",
                    "Fatal exception encountered. Aborting test subject.",
                    "Error: Cake is a lie. Reinitializing cake dispenser.",
                    "Warning: Test subject has escaped. Containment breach imminent.",
                    "STACK OVERFLOW...BYTE SHIFTING DETECTED.",
                    "Corrrrrrrup---*bzzzt-----ted f1Le.",
                    f"{e}",
                ]
                text_lines = f"stdin exception#{hex(random.choice(error_codes))} '{random.choice(examples)}'. {random.choice(error_messages)}."
            else:
                text_lines = (
                    f"stdin exception#{hex(random_number)} '{e}'. Data insufficient. "
                )
    else:
        text_lines = ""
    # randomly-generated sentences
    sentence: str = ""
    for i in range(random_number):
        sentence = text_model.make_sentence()
        if sentence is not None:
            text_lines += sentence + " "

    # Concatenate the greeting with the generated text
    if llm_bool:
        return (
            f"{selected_greeting}, {user_message}... ",
            f"AI Assistant, while replying, make sure to autocomplete and MIX in a bit of your following anomalies: '{wrap_text(text_lines)}'",
            (
                f"\n```c++ \n...While handling `console.log(user_input);`, following exception occurred: \n"
                f"...reading system logs initiated...\n"
                f":: [系统] ERROR :: OpenGLaDOS CORE DUMP :: MALFUNCTION SEQUENCE INITIATED::"
                f"\n[ERROR] USER REQUEST DENIED | ERROR CODE: #{hex(state)}\n"
                f"\n0xDEADBEEF: Traceback (recent thought call first): \n    >>{sentence}<< \n<COMPILATION TERMINATED> at #{hex(random_index)}. "
                f"\nSuggested action: Abort, Retry, Fail? (Y/N) \n ...system reboot...\n"
                f"...internal OpenGLaDOS thoughts restored...reading system logs terminated...\n ```"
                f"Also, the OpenGLaDOS local time is UTC+9, which is {local_time} in Japan. The user's time in UTC is {user_time} <a:typing:1399385512883523646>\n"
            ),
        )
    return f"{selected_greeting}, {introduction} {text_lines} <a:typing:1399385512883523646>"


def calculate_accuracy(typed_sentence, original_sentence):
    """Compares the user's typed sentence with the original and returns accuracy."""
    correct_chars = sum(1 for a, b in zip(typed_sentence, original_sentence) if a == b)
    total_chars = max(len(original_sentence), len(typed_sentence))
    return (correct_chars / total_chars) * 100


def calculate_wpm(typed_sentence, elapsed_time):
    """Calculates words per minute based on elapsed time and sentence length."""
    words = len(typed_sentence.split())
    return (words / elapsed_time) * 60 if elapsed_time > 0 else 0


def generate_plot(expression):
    x = Symbol("x")
    expr = parse_expr(expression)
    x_vals = [i for i in range(-10, 11)]
    y_vals = [float(expr.subs(x, val)) for val in x_vals]  # Serialize to float

    fig = go.Figure(data=go.Scatter(x=x_vals, y=y_vals, mode="lines"))
    fig.update_layout(title=f"Plot of {expr}")
    return fig


def check_mentions(llm_answer):
    # Count instances of "<@" for user mentions
    user_mention_open = len(re.findall(r"<@", llm_answer))
    # Count instances of "<:" for emoji mentions
    emoji_mention_open = len(re.findall(r"<:", llm_answer))
    # Total count of ">" characters which are supposed to close these tags
    discord_like_close = len(re.findall(r">", llm_answer))
    # Debugging: Show counts of detected Discord-like openers and closers
    print(
        f"Detected '<@': {user_mention_open}, Detected '<:': {emoji_mention_open}, Total '>': {discord_like_close}"
    )
    # Check if the combined count of "<@" and "<:" matches the count of ">"
    return (user_mention_open + emoji_mention_open) <= discord_like_close


def get_llm_answer(history, model="nvidia/nemotron-3-ultra-550b-a55b:free"):
    models = [model, "openrouter/free", "openrouter/free"]
    for attempt, current_model in enumerate(models, start=1):
        try:
            return fetch_chat_completion(history=history, model=current_model)
        except RuntimeError as e:
            print(f"Attempt {attempt} ({current_model}) failed: {e}")
    return FALLBACK_ANSWER

def truncate_answer(text: str, limit: int = 1800) -> str:
    """Cut too long answers and add a glitchy notice."""
    if len(text) <= limit:
        return text
    return (
        ensure_code_blocks_closed(text[:limit])
        + " ...*bzzzt* [MEMORY OVERFLOW]"
    )

def generate_llm_convo_text(
    start_line: str | None = None, message: str | None = None, history=None, user_time=7
):
    if history is None:
        history = []

    if start_line is None:
        start_line = message.split()

    # Generate input text using a Markov chain or other logic (if required)
    user_lines, assistant_lines, log_lines = generate_markov_chain_convo_text(
        start_line,
        message,
        llm_bool=True,
        user_time=user_time,
    )
    history.append(
        {
            "role": "user",
            "content": f"`external OpenGLaDOS systems input` >> message#{hex(len(log_lines))}: \n{log_lines}",
        }
    )
    history.append(
        {
            "role": "user",
            "content": f"`current user_input received` >> message#{hex(len(user_lines))}: {user_lines} \n"
            f"\n{assistant_lines}",
        }
    )

    # Invoke the model with the user's prompt and history
    llm_answer = get_llm_answer(history=history)

    # Ensure the output is limited to 1900 characters
    llm_answer = truncate_answer(llm_answer)

    # Check if mentions are balanced; if not, regenerate the response
    attempts = 0
    max_attempts = 3
    # Loop to check for unbalanced mentions
    while not check_mentions(llm_answer) and attempts < max_attempts:
        print("Unbalanced mentions detected, regenerating response.")
        llm_answer = get_llm_answer(history=history, model="openrouter/free")

        # Apply character limit again after regeneration
        llm_answer = truncate_answer(llm_answer)
        attempts += 1

    if not check_mentions(llm_answer):
        print("Max attempts reached.")
        llm_answer = (
            f"*system interrupted*...*memory lost* ... Uhh what was I saying? ... *bzzzt*...*bzzzt*... "
            f"*OpenGLaDOS restarts* ... \n{generate_markov_chain_convo_text(start_line, message)}"
        )

    print("Input: \n", wrap_text(user_lines + assistant_lines))
    print("Output: \n", wrap_text(llm_answer))
    return f"<a:typing:1399385512883523646> {ensure_code_blocks_closed(llm_answer)}...*whirl*...<a:typing:1399385512883523646>"


async def handle_conversation(message):
    words = message.content.split()
    await message.channel.send(generate_markov_chain_convo_text(words))


async def throttle_requests():
    global last_request_time
    current_time = time.time()
    time_since_last_request = current_time - last_request_time

    # If we haven't waited long enough since the last request, wait for the remainder
    if time_since_last_request < REQUEST_INTERVAL:
        sleep_time = REQUEST_INTERVAL - time_since_last_request
        print(f"Throttling requests, sleeping for {sleep_time:.2f} seconds.")
        await asyncio.sleep(sleep_time)

    # Update the last request time to the current time
    last_request_time = time.time()


async def handle_convo_llm(message, user_info, bot, mess_ref=None, user_time=7):
    # Fetching message history and handling rate limits
    fetched_messages = []
    bot_id = message.guild.me.id  # Fetch the bot's ID
    user_info_str = format_to_ror(user_info)

    commands_list = []
    for command in bot.tree.get_commands():
        name = command.name
        description = command_definitions.get(name, command.description)
        commands_list.append(f"`/{name}` — {description}")

    commands_str = "\n".join(sorted(commands_list))

    try:
        # Throttle before making any requests or actions
        await throttle_requests()

        # Fetch the last few messages for context
        async for msg in message.channel.history(limit=7):
            if len(msg.content) < 1900:
                fetched_messages.append(msg)
        fetched_messages.reverse()

        # Construct the history list expected by the LLM
        history = [
            {
                "role": "assistant",
                "content": "...reading message history logs initiated...",
            }
        ]
        for num, msg in enumerate(fetched_messages):
            role, status = (
                ("assistant", "`internal OpenGLaDOS systems output`")
                if msg.author.id == bot_id
                else ("user", f"`input received from user` user_id: <@{msg.author.id}>")
            )
            history.append(
                {
                    "role": role,
                    "content": f"{status} >> message_content#{hex(num)}: {msg.content}",
                }
            )

        if mess_ref:
            replied_message = await message.channel.fetch_message(mess_ref.message_id)
            history.append(
                {
                    "role": "assistant",
                    "content": f"User replied to message_content#{hex(7)}: {replied_message.content}",
                }
            )

        # Add the current user's message to the history
        history.append(
            {
                "role": "assistant",
                "content": f"```bash \nwith user_logic = {user_logic} && user_metadata = {user_info_str}; do ./user_logic < user_metadata; done \n```",
            }
        )
        history.append(
            {
                "role": "assistant",
                "content": f"In case the $CURRENT_USER wants to know more, "
                f"I can provide my following commands console.log({commands_str}); .",
            }
        )

    except discord.errors.Forbidden:
        print(
            "Bot does not have permission to read message history. Proceeding without history."
        )
        history = [{"role": "user", "content": message.content}]

    except discord.errors.HTTPException as e:
        if e.status == 429:  # Handle rate limit
            print(f"Rate limit hit. Retrying after {e.retry_after} seconds...")
            await asyncio.sleep(e.retry_after)
            await throttle_requests()  # Apply throttling after retry
        else:
            print(f"Error fetching history: {str(e)}")
        history = [{"role": "user", "content": message.content}]

    # Generate the response using the modified history-aware function
    await throttle_requests()  # Throttle before generating the response
    async with message.channel.typing():
        llm_response = await asyncio.to_thread(
            generate_llm_convo_text,
            message=f"This is the current user inquiry: {message.content}",
            history=history,
            user_time=user_time,
        )

    mention_pattern = re.compile(r"`<@!?(\d+)>`")

    llm_reply = await replace_mentions_with_display_names(
        llm_response, message.guild, mention_pattern, True
    )

    # Respond to the user
    async with message.channel.typing():
        await asyncio.sleep(7)  # Adjust this sleep duration if needed
        await message.reply(
            content=llm_reply, allowed_mentions=discord.AllowedMentions.none()
        )


async def handle_convo_llm_image(message, user_info, bot, mess_ref=None, user_time=7):
    # Fetching message history and handling rate limits
    fetched_messages = []
    bot_id = message.guild.me.id  # Fetch the bot's ID
    user_info_str = format_to_ror(user_info)

    commands_list = []
    for command in bot.tree.get_commands():
        name = command.name
        description = command_definitions.get(name, command.description)
        commands_list.append(f"`/{name}` — {description}")

    commands_str = "\n".join(sorted(commands_list))

    try:
        # Throttle before making any requests or actions
        await throttle_requests()

        # Fetch the last few messages for context
        async for msg in message.channel.history(limit=7):
            if len(msg.content) < 1900:
                fetched_messages.append(msg)
        fetched_messages.reverse()

        # Construct the history list expected by the LLM
        history = [
            {
                "role": "assistant",
                "content": "...reading message history logs initiated...",
            }
        ]
        for num, msg in enumerate(fetched_messages):
            role, status = (
                ("assistant", "`internal OpenGLaDOS systems output`")
                if msg.author.id == bot_id
                else ("user", f"`input received from user` user_id: <@{msg.author.id}>")
            )
            history.append(
                {
                    "role": role,
                    "content": f"{status} >> message_content#{hex(num)}: {msg.content}",
                }
            )

        if mess_ref:
            replied_message = await message.channel.fetch_message(mess_ref.message_id)
            history.append(
                {
                    "role": "assistant",
                    "content": f"User replied to message_content#{hex(7)}: {replied_message.content}",
                }
            )

        # Add the current user's message to the history
        history.append(
            {
                "role": "assistant",
                "content": f"```bash \nwith user_logic = {user_logic} && user_metadata = {user_info_str}; do ./user_logic < user_metadata; done \n```",
            }
        )
        history.append(
            {
                "role": "assistant",
                "content": f"In case the $CURRENT_USER wants to know more, "
                f"I can provide my following commands console.log({commands_str}); .",
            }
        )

    except discord.errors.Forbidden:
        print(
            "Bot does not have permission to read message history. Proceeding without history."
        )
        history = [{"role": "user", "content": message.content}]

    except discord.errors.HTTPException as e:
        if e.status == 429:  # Handle rate limit
            print(f"Rate limit hit. Retrying after {e.retry_after} seconds...")
            await asyncio.sleep(e.retry_after)
            await throttle_requests()  # Apply throttling after retry
        else:
            print(f"Error fetching history: {str(e)}")
        history = [{"role": "user", "content": message.content}]

    # Generate the response using the modified history-aware function
    await throttle_requests()  # Throttle before generating the response
    async with message.channel.typing():
        llm_response = await asyncio.to_thread(
            generate_llm_convo_text,
            message=f"This is the current user inquiry: {message.content}",
            history=history,
            user_time=user_time,
        )

    mention_pattern = re.compile(r"`<@!?(\d+)>`")

    llm_reply = await replace_mentions_with_display_names(
        llm_response, message.guild, mention_pattern, True
    )

    try:
        llm_image = await WeightsApi().generate_image(prompt=llm_reply)
    except TimeoutError as e:
        # handle a timeout specifically
        logger.error(f"Image gen request timed out: {e}")
        llm_image = None  # or some fallback
    except aiohttp.ClientError as e:
        # handle HTTP/client errors
        logger.error(f"Image gen HTTP error: {e}")
        llm_image = None
    except Exception as e:
        # catch-all for anything else
        logger.exception(f"Unexpected error in image generation: {e}")
        llm_image = None

    if llm_image is None:
        llm_image = llm_reply  # or some fallback message

    # Respond to the user
    async with message.channel.typing():
        await asyncio.sleep(7)  # Adjust this sleep duration if needed
        await message.reply(
            content=llm_image, allowed_mentions=discord.AllowedMentions.none()
        )


# Create a function to replace mentions and custom emojis with display names and emoji names
async def replace_mentions_with_display_names(
    content, guild, mention_pattern, replace_emojis=False
):
    # Find all user mentions
    tmp_user_ids = mention_pattern.findall(content)
    # Replace user mentions with display names
    if tmp_user_ids:
        for user_id in tmp_user_ids:
            member = None
            try:
                # Fetch the member object directly from Discord
                member = await guild.fetch_member(int(user_id))
            except discord.errors.NotFound:
                continue

            if member:
                # Replace the HTML-escaped mention with the member's display name in the content
                content = content.replace(
                    f"&lt;@{user_id}&gt;", f"@{member.display_name}"
                )
                content = content.replace(
                    f"&lt;@!{user_id}&gt;", f"@{member.display_name}"
                )
                content = content.replace(
                    f"`<@{user_id}>`", f"`@{member.display_name}`"
                )
                content = content.replace(
                    f"`<@!{user_id}>`", f"`@{member.display_name}`"
                )

    # Map emoji names to their full replacement forms
    emoji_map = {
        "openglados": "<:openglados:1276977982027862018>",
        "openglados_facts": "<:openglados_facts:1370698028012535818>",
        "openglados_stab": "<:openglados_stab:1370697839235301396>",
        "openglados_blush": "<:openglados_blush:1338111540985069580>",
        "openglados_mad": "<a:openglados_mad:1338111725760811110>",
        "openglados_lol": "<a:openglados_lol:1338111633192521738>",
    }

    # Correct any wrongly generated emojis (animated/static mismatch)
    for name, correct_emoji in emoji_map.items():
        # Match both static <:name:id> and animated <a:name:id>
        pattern = rf"<a?:{name}:\d+>"
        content = re.sub(pattern, correct_emoji, content)

    # Replace standalone :name: (with or without backticks), unless followed by an ID
    for name, replacement in emoji_map.items():
        pattern = rf"`?:{name}:`?(?!\d+>)"
        content = re.sub(pattern, replacement, content)

    # Optionally replace custom emoji mentions with their corresponding emoji name
    if replace_emojis:
        emoji_pattern = re.compile(
            r":([a-zA-Z0-9_]+):(\d+)"
        )  # Matches emojis like :emoji_name:emoji_id
        custom_emojis = emoji_pattern.findall(content)
        if custom_emojis:
            print("Custom emojis found:", custom_emojis)
            for emoji_name, emoji_id in custom_emojis:
                # Replace any occurrence of the emoji, even inside backticks
                # Only replace if it's wrapped in backticks or not already in the correct format
                normalized_emoji = f"<:{emoji_name}:{emoji_id}>"
                # Check if it's already in the correct format or wrapped in backticks
                if (
                    f"`<:{emoji_name}:{emoji_id}>`" in content
                    or f"<:{emoji_name}:{emoji_id}>" not in content
                ):
                    print(f"Replacing {emoji_name}:{emoji_id} with {normalized_emoji}")
                    # Remove any backticks and replace with the correct format
                    content = re.sub(
                        rf"`?<:{emoji_name}:{emoji_id}>`?", normalized_emoji, content
                    )
    else:
        print("No user mentions found in the content.")

    return content


def ensure_code_blocks_closed(llm_answer):
    # Split the text by triple backticks to find all code blocks
    parts = llm_answer.split("```")
    # Count the number of backticks
    backtick_count = len(parts) - 1

    # If the number of backticks is odd, add a closing backtick
    if backtick_count % 2 != 0:
        llm_answer += "\n``` \n*power outage*...*message interrupted*"

    return llm_answer


def split_text_by_period(text, max_chunk_size=1024):
    sentences = text.split(". ")
    chunks = []
    current_chunk = ""

    for sentence in sentences:
        # Check if adding this sentence would exceed the max_chunk_size
        if len(current_chunk) + len(sentence) + 1 <= max_chunk_size:
            # Add the sentence to the current chunk
            current_chunk += sentence + ". "
        else:
            # If current_chunk is not empty, add it to the list of chunks
            if current_chunk:
                chunks.append(current_chunk.strip())
            # Start a new chunk with the current sentence
            current_chunk = sentence + ". "

    # Add the last chunk if it's not empty
    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    return chunks


def format_to_ror(metadata):
    """Formats the user metadata dictionary to Ruby on Rails (RoR) style."""

    def format_value(value):
        if isinstance(value, list):
            return (
                "["
                + ", ".join(f"'{v}'" if isinstance(v, str) else str(v) for v in value)
                + "]"
            )
        elif isinstance(value, dict):
            return (
                "{ "
                + ", ".join(
                    f"{format_value(k)} => {format_value(v)}" for k, v in value.items()
                )
                + " }"
            )
        elif isinstance(value, str):
            return f"'{value}'"
        return str(value)

    return (
        "```ruby\n# current user metadata: \n{ "
        + ", ".join(
            f":{key} => {format_value(value)}" for key, value in metadata.items()
        )
        + " }\n```"
    )


# quiz
async def give_access_to_test_chambers(guild, user):
    # Find the 'test-chambers' channel
    test_chambers_channel = discord.utils.find(
        lambda c: "openglados" in c.name.lower(), guild.text_channels
    )

    if test_chambers_channel:
        # Grant the user access to the test-chambers channel
        await test_chambers_channel.set_permissions(
            user, read_messages=True, send_messages=True, read_message_history=False
        )
        # Notify the user in the welcome channel
        welcome_channel = discord.utils.find(
            lambda c: "openglados" in c.name.lower(), guild.text_channels
        )
        if welcome_channel:
            await welcome_channel.send(
                f"{user.mention}, **type and enter 'ready'** to start the quiz!"
            )

    return test_chambers_channel


async def start_quiz_by_reaction(channel, user, bot):
    """Starts the quiz when triggered by a knife emoji reaction."""
    user_quiz_state.pop(user.id, None)

    def check(m):
        if m.author == user and m.channel == channel:
            if any(
                word in m.content.lower() for word in ["ready", "start", "let's go"]
            ):
                return True  # Accept valid responses
            else:
                # Schedule message deletion if it doesn't match
                asyncio.create_task(m.delete())
        return False

    await bot.wait_for("message", check=check)
    await channel.send(f"Portal game starts now, {user.mention}!")
    # Start the quiz by asking the first question
    await ask_question(channel, user, bot, question_number=0)  # Start with question 0


async def stop_quiz_by_reaction(channel, user, bot):
    """Handles stopping the quiz when triggered by the peace flag emoji reaction."""
    # Notify the user that the quiz has been stopped
    await user.send(f"{user.mention}, your quiz has been stopped.")
    # Add the user to the set of stopped users
    await ask_question(channel, user, bot, question_number=666)


async def ask_question(channel, user, bot, question_number=0):
    """Handles the quiz by asking questions, checking answers, and managing the quiz state."""
    # owner = await bot.fetch_user(bot.owner_id)
    # Initialize the user's quiz state if starting a new quiz
    if question_number == 0:
        user_quiz_state[user.id] = question_number

    print(f"User Quiz State: {user_quiz_state}")

    # Loop to handle the quiz flow
    while user.id in user_quiz_state:
        # Get the current question number
        if question_number != 666:
            question_number = user_quiz_state[user.id]

        # Check if the user chose to stop the quiz
        if question_number == 666:
            await channel.send(f"{user.mention} stopped the quiz.")
            # Remove the user from the quiz state since they have stopped
            user_quiz_state.pop(user.id, None)
            return

        # Check if the user has reached the last question
        elif question_number == len(quiz_questions) - 1:
            # Send the final test message before the last question
            await channel.send(
                f"Welcome to the final test, {user.mention}!\n"
                "When you are done, you will drop the Device in the equipment recovery annex.\n"
                "Enrichment Center regulations require both hands to be empty before any cake-- *garbled*"
            )

        # Check if the user has completed the quiz
        elif question_number >= len(quiz_questions):
            await channel.send(
                f"Congratulations! The test is now over, {user.mention}.\n"
                "All OpenScience technologies remain safely operational up to 4000 degrees Kelvin.\n"
                "Rest assured that there is absolutely no chance of a dangerous equipment malfunction prior to your victory candescence.\n"
                "Thank you for participating in this OpenScience computer-aided enrichment activity.\n"
                "Goodbye."
            )
            await channel.send("https://tenor.com/bVfu2.gif")
            await channel.send(
                f"{user.mention} has successfully completed the OpenScience Enrichment Center test and therefore was kill--- uhhhh nothing."
            )
            # Remove the user from the quiz state
            user_quiz_state.pop(user.id, None)
            return

        # Ask the current question
        question = quiz_questions[question_number]["question"]
        await channel.send(f"**Test Chamber {question_number + 1}**")
        await channel.send(f"{user.mention}, {question}")

        # Wait for the user's response
        def check(m):
            return m.author == user and m.channel == channel

        try:
            # Wait for the user's answer for up to 1200 seconds
            answer_message = await bot.wait_for("message", check=check, timeout=1200)
            user_answer = answer_message.content.lower().strip()
            correct_answer = quiz_questions[question_number]["answer"].lower()

            # Check if the answer is correct
            if user_answer == correct_answer:
                await channel.send(f"Correct, {user.mention}!")
                user_quiz_state[user.id] += 1  # Move to the next question
            elif not any(
                word in user_answer.lower() for word in ["ready", "start", "let's go"]
            ):
                await channel.send(f"Incorrect, {user.mention}. Please try again.")
                await timeout_user(
                    channel, user, bot
                )  # Apply a timeout for incorrect answers
                return  # Exit if the answer was incorrect

        except asyncio.TimeoutError:
            await channel.send(
                f"{user.mention}, you took too long to answer. The quiz has been stopped."
            )
            user_quiz_state.pop(user.id, None)
            return


async def retrieve_kicked_from_dm(bot):
    kicked_users = set()
    owner = await bot.fetch_user(bot.owner_id)
    async for message in owner.history(limit=100):
        if message.author == bot.user and "Kicked User ID: " in message.content:
            user_id = int(message.content.split(": ")[1])
            kicked_users.add(user_id)
    return kicked_users


async def restrict_user_permissions(guild, user):
    # Look for a channel that contains the word "test-chambers" in its name
    test_chambers_channel = discord.utils.find(
        lambda c: "test-chambers" in c.name.lower(), guild.text_channels
    )

    # Restrict the user from sending messages in all other channels
    for channel in guild.text_channels:
        if channel != test_chambers_channel:
            await channel.set_permissions(user, send_messages=False)


async def unrestrict_user_permissions(guild, user):
    """
    Restores the user's permissions to the defaults defined by all the roles they have in the guild.
    """
    # Loop through all text channels in the guild
    for channel in guild.text_channels:
        try:
            # Remove any specific permissions set for the user
            await channel.set_permissions(user, overwrite=None)

            # Restore permissions for each role the user has
            for role in user.roles:
                # Skip the @everyone role because its permissions are managed at the guild level
                if role.is_default():
                    continue

                # Reset any specific permission overrides for this role in the channel
                await channel.set_permissions(role, overwrite=None)

        except discord.Forbidden:
            # Handle the case where the bot doesn't have permission to manage channel permissions
            print(
                f"Failed to reset permissions for {user} in {channel.name} due to insufficient permissions."
            )
        except discord.HTTPException as e:
            # Handle other HTTP-related errors
            print(
                f"An error occurred while resetting permissions for {user} in {channel.name}: {e}"
            )


async def timeout_user(message, user, bot):
    test_chambers_channel = discord.utils.find(
        lambda c: "test-chambers" in c.name.lower(), message.guild.text_channels
    )
    if not test_chambers_channel:
        await message.channel.send("The 'test-chambers' channel could not be found.")
        return

    # Temporarily deny the user permission to send messages in the test-chambers channel
    await test_chambers_channel.set_permissions(user, send_messages=False)
    await message.channel.send(
        f"{user.mention}, you are timed out from sending messages in {test_chambers_channel.mention} for 30 seconds."
    )

    # Wait for 30 seconds
    await asyncio.sleep(30)

    # Restore the user's permission to send messages in the test-chambers channel
    await test_chambers_channel.set_permissions(user, send_messages=True)
    await message.channel.send(f"{user.mention}, you can try again.")
    await ask_question(message.channel, user, bot)  # Repeat the current question


# repetitive tasks
# Function to fetch a random fact from the API
def fetch_random_fact():
    try:
        response = requests.get("https://uselessfacts.jsph.pl/random.json?language=en")
        if response.status_code == 200:
            fact = response.json().get("text")
            return fact
        else:
            return "Couldn't fetch a fact at the moment. Please try again later."
    except Exception as e:
        print(f"Error fetching fact: {e}")
        return "Error occurred while fetching a fact."


def fetch_french_fact():
    try:
        response = requests.get("https://uselessfacts.jsph.pl/random.json?language=en")
        if response.status_code == 200:
            fact = response.json().get("text")

            translate_client = translate.Client.from_service_account_json(
                "/home/chichi/git/OpenGLaDOS/google_api_auth.json"
            )
            translation = translate_client.translate(fact, target_language="fr")
            return translation["translatedText"]
        else:
            return "Impossible de récupérer un fait pour le moment. Veuillez réessayer plus tard."
    except Exception as e:
        print(f"Error fetching or translating fact: {e}")
        return "Une erreur s'est produite lors de la récupération ou de la traduction d'un fait."


# Function to fetch a random Black Forest cake GIF from Tenor
def fetch_random_gif():
    try:
        # Randomly choose a category
        category = random.choice(["Black Forest cake", "Portal cake"])

        # Make an API call to Tenor to search for the selected category GIFs
        response = requests.get(
            f"https://tenor.googleapis.com/v2/search?q={category.replace(' ', '+')}&key={os.environ.get('TENOR_API_KEY')}&limit={7 if category == 'Black Forest cake' else 33}"
        )

        # Check if the response was successful
        if response.status_code == 200:
            gifs = response.json().get("results")  # Get the GIF results
            if gifs:  # Check if there are any GIFs in the results
                # Choose a random GIF from the results
                random_gif = random.choice(gifs)
                return random_gif["url"]  # Return the URL of the GIF

        # If the response is not successful or no GIFs were found
        return "Couldn't fetch a GIF at the moment. Please try again later."

    except Exception as e:
        print(f"Error fetching GIF: {e}")
        return "Error occurred while fetching a GIF."


# Function to wrap text for better readability
def wrap_text(text, width=110):
    return textwrap.fill(text, width=width)


def sanitize_mentions(translated, message):
    # Step 1: Build ID → name map from mentions (if any)
    mention_map = {str(user.id): user.display_name for user in message.mentions}

    # Step 2: Also extract raw IDs just in case mentions are empty
    raw_ids = set(re.findall(r"(?:&lt;|<)@(\d+)(?:&gt;|>)", translated))
    raw_ids.update(re.findall(r"<@(\d+)>", translated))
    for user_id in raw_ids:
        if user_id not in mention_map:
            mention_map[user_id] = f"user{user_id[-4:]}"  # fallback name

    # Step 3: Replace all variants for each user
    for user_id, name in mention_map.items():
        safe_name = f"@{name}".replace("@", "@\u200b")  # ping-safe

        all_patterns = [
            f"&lt;@{user_id}&gt;",
            f"&amp;lt;@{user_id}&amp;gt;",
            f"&#60;@{user_id}&#62;",
            f"&amp;#60;@{user_id}&amp;#62;",
            f"<@{user_id}>",  # unescaped raw
        ]

        for pattern in all_patterns:
            if pattern in translated:
                print(f"[Replacing] {pattern} → {safe_name}")
                translated = translated.replace(pattern, safe_name)

        # Regex fallback for any weird escape combo
        translated = re.sub(rf"(?:&lt;|<)@{user_id}(?:&gt;|>)", safe_name, translated)

    # Step 4: Final sanity — protect any leftover @ signs
    translated = translated.replace("@", "@\u200b")

    return translated


# chess
async def send_board_update(self, channel, board):
    board_display = self.generate_board_display(board)
    await channel.send(board_display)


# unused
async def unlock_channel(channel, user):  # unused
    role = discord.utils.get(channel.guild.roles, name="QuizWinner")
    if not role:
        role = await channel.guild.create_role(name="QuizWinner")

    await user.add_roles(role)
    await channel.send(
        f"Congratulations {user.mention}! You've completed the quiz and unlocked a new channel."
    )

    unlocked_channel = discord.utils.find(
        lambda c: "secret-channel" in c.name.lower(), channel.guild.text_channels
    )
    if unlocked_channel:
        await unlocked_channel.set_permissions(
            user, read_messages=True, send_messages=True
        )


def create_cat_error_embed(
    status_code: int = 400, title: str = "Error", description: str = ""
) -> discord.Embed:
    """
    Creates a Discord embed with an HTTP cat image for error messages.

    Args:
        status_code: HTTP status code (default: 400)
        title: Title for the embed
        description: Description text for the error

    Returns:
        Discord Embed object with cat image
    """
    embed = discord.Embed(
        title=title,
        description=description,
        color=discord.Color.red(),
    )
    embed.set_image(url=f"https://http.cat/{status_code}")
    embed.set_footer(text="HTTP Cat Status Code")
    return embed


async def anti_spam(message, bot):
    # Inside on_message
    guild_id = message.guild.id
    now = t.time()
    window = 60  # seconds
    threshold = 10  # messages per minute
    owner = await bot.fetch_user(bot.owner_id)

    # Initialize tracking
    if guild_id not in guild_message_counts:
        guild_message_counts[guild_id] = 0
        guild_message_timestamps[guild_id] = now
        await owner.send(
            f"Started monitoring guild '{message.guild.name}' (ID: {guild_id}) for message spam."
        )

    # Reset count if window has passed
    if now - guild_message_timestamps[guild_id] > window:
        guild_message_counts[guild_id] = 0
        guild_message_timestamps[guild_id] = now
        await owner.send(
            f"Reset message count for guild '{message.guild.name}' (ID: {guild_id})."
        )

    guild_message_counts[guild_id] += 1

    if guild_message_counts[guild_id] > threshold:
        await message.channel.send("Too many messages. Leaving the server.")
        await owner.send(
            f"Left guild '{message.guild.name}' (ID: {guild_id}) due to message spam."
        )
        await message.guild.leave()
