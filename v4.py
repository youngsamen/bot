import os
import subprocess
import json
import requests
import whisper
from telegram import Update
from telegram.ext import Application, MessageHandler, ContextTypes, filters, CommandHandler

# =========================
# CONFIGURATION (از متغیرهای محیطی یا مستقیم)
# =========================

TOKEN = "8805250183:AAEhn0Vn4Qh6cNgvzSlbfpJeOD9LsgkGL-I"

# تنظیمات مخصوص مدل دلخواه شما
API_KEY = "AQ.Ab8RN6Lt9P1cbMBXAa0v6VDHbfiQejKrHZORqxPiNte2FaSjZA"

MODEL_NAME = "gemini-2.5-flash"

API_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"{MODEL_NAME}:generateContent?key={API_KEY}"
)

# مسیر ffmpeg
os.environ["PATH"] += os.pathsep + r"C:\Users\Click\Desktop\ffmpeg-8.1.1-essentials_build\bin"
os.makedirs("voices", exist_ok=True)

# =========================
# WHISPER (محلی)
# =========================

print("Loading Whisper model...")
whisper_model = whisper.load_model("base")
print("Whisper loaded.")

# =========================
# تابع عمومی برای هر مدل (OpenAI-compatible)
# =========================

def check_grammar_with_llm(original_text: str):
    prompt = f"""
You are an AI English teacher.

1. Count grammar mistakes.
2. Correct the text.
3. Show up to 5 main mistakes.
4. Give a score from 0 to 100.
5. Determine CEFR level.
6. Give short advice to avoid these mistakes in future.
7. Create one practice exercise based on the user's mistakes.

Return ONLY valid JSON:

{{
  "corrected_text": "...",
  "error_count": 0,
  "mistakes": [
    {{
      "original_fragment": "...",
      "suggestion": "..."
    }}
  ],
  "score": 0,
  "level": "A1",
  "advice": "...",
  "practice": "..."
}}

Text:
{original_text}
"""

    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": prompt
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json"
        }
    }

    try:
        response = requests.post(
            API_URL,
            json=payload,
            timeout=180
        )

        response.raise_for_status()

        result = response.json()

        content = result["candidates"][0]["content"]["parts"][0]["text"]

        data = json.loads(content)

        return data

    except Exception as e:
        print("Gemini API error:", e)

        return {
            "corrected_text": original_text,
            "error_count": 0,
            "mistakes": [],
            "score": 0,
            "level": "Unknown",
            "error": str(e)
        }
# =========================
# ساخت پاسخ تلگرام
# =========================

def build_response(original: str, llm_result: dict):
    corrected = llm_result.get("corrected_text", original)
    error_count = llm_result.get("error_count", 0)
    mistakes_list = llm_result.get("mistakes", [])
    score_val = llm_result.get("score", 0)
    level_val = llm_result.get("level", "?")
    advice = llm_result.get("advice", "No advice available.")
    practice = llm_result.get("practice", "No practice available.")

    if mistakes_list:
        mistakes_text = "\n".join(
            f"• {m.get('original_fragment', '?')} → {m.get('suggestion', 'no suggestion')}"
            for m in mistakes_list[:5]
        )
    else:
        mistakes_text = "No major mistakes found."

    response = f"""
📚 AI English Teacher

📝 Original:
{original}

🤖 Corrected:
{corrected}

📌 Errors Found:
{error_count}

❌ Main Mistakes:
{mistakes_text}

📊 Score:
{score_val}/100

🎯 Level:
{level_val}

🎓 Advice:
{advice}

✍ Practice:
{practice}

(Dev by young_samen)
"""
    return response

# =========================
# تبدیل صدا به متن (Whisper)
# =========================

def transcribe_audio(path):
    result = whisper_model.transcribe(path, fp16=False)
    return result["text"].strip()

# =========================
# هندلرهای تلگرام
# =========================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Send me an English voice message.\n"
        f"I'll check it using model: {MODEL_NAME}"
    )

async def voice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    path = None
    try:
        message = update.message
        if message.voice:
            tg_file = await message.voice.get_file()
            file_id = message.voice.file_unique_id
        elif message.audio:
            tg_file = await message.audio.get_file()
            file_id = message.audio.file_unique_id
        else:
            return

        path = f"voices/{file_id}.ogg"
        await tg_file.download_to_drive(path)
        print("Audio downloaded:", path)

        mp3_path = path.replace(".ogg", ".mp3")
        
        subprocess.run([
            "ffmpeg",
            "-i", path,
            "-ar", "16000",
            "-ac", "1",
            mp3_path
        ])

        text = transcribe_audio(mp3_path)

        if not text:
            await message.reply_text("❌ Could not detect speech.")
            return

        if len(text) > 4000:
            text = text[:4000]

        llm_result = check_grammar_with_llm(text)

        if "error" in llm_result:
            await message.reply_text(
                f"❌ Model API error:\n{llm_result['error']}\n\nOriginal text:\n{text}"
            )
        else:
            reply = build_response(text, llm_result)
            await message.reply_text(reply)

    except Exception as e:
        import traceback
        print(traceback.format_exc())
        await update.message.reply_text(f"❌ Error:\n{str(e)}")
    finally:
        if path and os.path.exists(path):
            os.remove(path)

        if 'mp3_path' in locals() and os.path.exists(mp3_path):
            os.remove(mp3_path)

# =========================
# اصلی
# =========================

def main():
    app = (
    Application.builder()
    .token(TOKEN)
    .read_timeout(300)
    .write_timeout(300)
    .connect_timeout(300)
    .pool_timeout(300)
    .build()
)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, voice_handler))

    print(f"Bot started with model: {MODEL_NAME}")
    print(f"API URL: {API_URL}")
    app.run_polling()

if __name__ == "__main__":
    main()