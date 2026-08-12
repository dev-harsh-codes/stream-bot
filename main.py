import asyncio
import hashlib
import json
import logging
import math
import os

# Fix for Python 3.12+ — pyrogram needs an event loop at import time
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from aiohttp import web
from pyrogram import Client, filters
from pyrogram.types import Message

# ============================================
#  CONFIG
# ============================================
API_ID = int(os.environ.get("API_ID", "18882202"))
API_HASH = os.environ.get("API_HASH", "9dd863743f68457cacf496f313df1610")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "8874228955:AAF3c1X_pYMPJQ-mwSZW_O8g6hkcJhrR2I8")
PORT = int(os.environ.get("PORT", "8080"))
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080").rstrip("/")

CHUNK_SIZE = 1024 * 1024  # 1MB — Telegram chunk size

DB_FILE = "file_db.json"

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(name)s | %(message)s")
log = logging.getLogger("StreamBot")

# ============================================
#  SIMPLE FILE DATABASE (JSON persistence)
# ============================================
def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_db(db):
    with open(DB_FILE, "w") as f:
        json.dump(db, f, indent=2)

file_db = load_db()

# ============================================
#  PYROGRAM BOT CLIENT
# ============================================
bot = Client(
    "stream_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True,
)


@bot.on_message(filters.command("start"))
async def cmd_start(client: Client, message: Message):
    await message.reply(
        "🎬 **Video to Link Bot**\n\n"
        "📹 Mujhe video bhejo — main streaming link de dunga!\n"
        "🔒 Stream-only, download nahi hogi.\n\n"
        "**Made by** @the_developer_harsh",
        quote=True,
    )


@bot.on_message(filters.command("myfiles"))
async def cmd_myfiles(client: Client, message: Message):
    user_files = {
        k: v for k, v in file_db.items()
        if v.get("chat_id") == message.chat.id
    }
    if not user_files:
        await message.reply("❌ Koi file nahi mili.", quote=True)
        return

    text = "📁 **Teri files:**\n\n"
    for uid, info in user_files.items():
        size = info["file_size"] / (1024 * 1024)
        text += f"▸ [{info['file_name']}]({BASE_URL}/watch/{uid}) — {size:.1f} MB\n"

    await message.reply(text, quote=True, disable_web_page_preview=True)


@bot.on_message(filters.video | filters.document | filters.animation)
async def handle_media(client: Client, message: Message):
    try:
        log.info(f"Received media from {message.chat.id}")
        media = message.video or message.document or message.animation
        if not media:
            return

        # Only accept video files
        mime = getattr(media, "mime_type", "") or ""
        if message.document and not mime.startswith("video"):
            await message.reply("❌ Sirf video files bhejo bhai!", quote=True)
            return

        # Generate short unique ID
        raw = f"{message.chat.id}_{message.id}_{media.file_unique_id}"
        uid = hashlib.md5(raw.encode()).hexdigest()[:12]

        file_db[uid] = {
            "chat_id": message.chat.id,
            "message_id": message.id,
            "file_name": getattr(media, "file_name", None) or "video.mp4",
            "file_size": media.file_size,
            "mime_type": mime or "video/mp4",
        }
        save_db(file_db)

        size_mb = media.file_size / (1024 * 1024)
        watch_url = f"{BASE_URL}/watch/{uid}"

        await message.reply(
            f"✅ **Link ready hai bhai!**\n\n"
            f"🎬 **Watch:** {watch_url}\n\n"
            f"📁 `{file_db[uid]['file_name']}`\n"
            f"📦 Size: `{size_mb:.1f} MB`\n\n"
            f"🔒 Stream only — no download!",
            quote=True,
            disable_web_page_preview=True,
        )
        log.info(f"New file: {uid} — {file_db[uid]['file_name']} ({size_mb:.1f} MB)")
    except Exception as e:
        log.error(f"Error in handle_media: {e}", exc_info=True)
        await message.reply(f"❌ Error: {e}", quote=True)


# ============================================
#  HTML PLAYER TEMPLATE
# ============================================
PLAYER_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="description" content="Stream video — no downloads allowed">
<title>🎬 {{FILE_NAME}} — StreamPlayer</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
<style>
*,*::before,*::after{margin:0;padding:0;box-sizing:border-box}
:root{
  --bg:#0a0a0f;--bg2:#111118;--text:#e8e8ed;--text2:#8b8b9e;--text3:#55556a;
  --accent:#6c5ce7;--accent2:#a29bfe;--accent3:#fd79a8;--tg:#2AABEE;
  --border:rgba(255,255,255,0.06);--glow:rgba(108,92,231,0.4);--r:16px;
}
html{scroll-behavior:smooth}
body{
  font-family:'Inter',sans-serif;background:var(--bg);color:var(--text);
  min-height:100vh;overflow-x:hidden;-webkit-font-smoothing:antialiased;
  -webkit-user-select:none;user-select:none;
}

/* BG Orbs */
.bg-anim{position:fixed;inset:0;z-index:0;pointer-events:none;overflow:hidden}
.orb{position:absolute;border-radius:50%;filter:blur(120px);opacity:.22;animation:fl 20s ease-in-out infinite}
.o1{width:500px;height:500px;background:var(--accent);top:-10%;right:-5%}
.o2{width:400px;height:400px;background:var(--accent3);bottom:-10%;left:-5%;animation-delay:-7s}
.o3{width:350px;height:350px;background:var(--accent2);top:50%;left:40%;animation-delay:-14s}
@keyframes fl{0%,100%{transform:translate(0,0) scale(1)}25%{transform:translate(50px,-30px) scale(1.1)}50%{transform:translate(-30px,50px) scale(.9)}75%{transform:translate(40px,20px) scale(1.05)}}

/* Header */
.hdr{position:sticky;top:0;z-index:100;display:flex;justify-content:space-between;align-items:center;
  padding:14px 28px;background:rgba(10,10,15,.8);backdrop-filter:blur(20px);border-bottom:1px solid var(--border)}
.logo{display:flex;align-items:center;gap:10px}
.logo-i{width:36px;height:36px;background:linear-gradient(135deg,var(--accent),var(--accent3));
  border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:14px;color:#fff;
  box-shadow:0 4px 15px var(--glow)}
.logo-t{font-size:18px;font-weight:700;background:linear-gradient(135deg,var(--text),var(--accent2));
  -webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}
.tg-btn{display:flex;align-items:center;gap:8px;padding:9px 18px;background:rgba(42,171,238,.1);
  border:1px solid rgba(42,171,238,.25);border-radius:50px;color:var(--tg);text-decoration:none;
  font-size:13px;font-weight:500;transition:all .3s}
.tg-btn:hover{background:rgba(42,171,238,.2);border-color:rgba(42,171,238,.5);transform:translateY(-2px);
  box-shadow:0 4px 20px rgba(42,171,238,.2)}
.tg-btn svg{width:18px;height:18px}

/* Main */
.main{position:relative;z-index:1;max-width:960px;margin:0 auto;padding:36px 20px 50px}

/* Player */
.pc{position:relative;border-radius:var(--r);margin-bottom:40px}
.glow{position:absolute;inset:-2px;border-radius:calc(var(--r) + 2px);
  background:linear-gradient(135deg,var(--accent),var(--accent3),var(--accent2),var(--accent));
  background-size:300% 300%;animation:bg 6s ease infinite;z-index:-1;opacity:.6}
@keyframes bg{0%,100%{background-position:0% 50%}50%{background-position:100% 50%}}
.pw{position:relative;width:100%;padding-bottom:56.25%;background:#000;border-radius:var(--r);overflow:hidden}
.pw video{position:absolute;inset:0;width:100%;height:100%;background:#000;object-fit:contain}
video::-internal-media-controls-download-button{display:none}
video::-webkit-media-controls-enclosure{overflow:hidden}
video::-webkit-media-controls-panel{width:calc(100% + 30px)}

/* Play overlay */
.po{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;
  gap:14px;background:rgba(0,0,0,.5);backdrop-filter:blur(4px);z-index:5;cursor:pointer;transition:opacity .4s}
.po.hid{opacity:0;pointer-events:none}
.po-btn{width:76px;height:76px;border:none;border-radius:50%;background:linear-gradient(135deg,var(--accent),var(--accent3));
  color:#fff;cursor:pointer;display:flex;align-items:center;justify-content:center;
  box-shadow:0 8px 30px var(--glow);transition:all .3s;animation:pp 2.5s ease-in-out infinite}
.po-btn:hover{transform:scale(1.12)}
.po-btn svg{width:34px;height:34px;margin-left:4px}
@keyframes pp{0%,100%{box-shadow:0 8px 30px var(--glow)}50%{box-shadow:0 8px 50px var(--glow),0 0 60px rgba(108,92,231,.2)}}
.po-t{font-size:13px;color:rgba(255,255,255,.75);font-weight:500}

/* Info bar */
.pi{display:flex;justify-content:space-between;align-items:center;padding:12px 18px;
  background:var(--bg2);border-radius:0 0 var(--r) var(--r);border-top:1px solid var(--border)}
.pi-l{display:flex;align-items:center;gap:10px}
.dot{width:8px;height:8px;background:#00b894;border-radius:50%;animation:pu 2s ease-in-out infinite}
@keyframes pu{0%,100%{opacity:1;box-shadow:0 0 0 0 rgba(0,184,148,.4)}50%{opacity:.7;box-shadow:0 0 0 6px rgba(0,184,148,0)}}
.pi-l span:last-child{font-size:13px;color:var(--text2);font-weight:500}
.badge{display:flex;align-items:center;gap:6px;font-size:12px;color:#00b894;font-weight:500;
  padding:5px 12px;background:rgba(0,184,148,.08);border-radius:50px;border:1px solid rgba(0,184,148,.15)}
.badge svg{width:14px;height:14px}

/* Features */
.feats{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.fc{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:24px 18px;
  text-align:center;transition:all .3s}
.fc:hover{background:rgba(255,255,255,.03);border-color:var(--border);transform:translateY(-3px);
  box-shadow:0 8px 32px rgba(0,0,0,.4)}
.fc-i{font-size:28px;margin-bottom:12px}
.fc h3{font-size:14px;font-weight:600;margin-bottom:4px}
.fc p{font-size:12px;color:var(--text2);line-height:1.5}

/* Footer */
.ftr{position:relative;z-index:1;text-align:center;padding:24px;border-top:1px solid var(--border);
  background:rgba(10,10,15,.6);backdrop-filter:blur(10px)}
.ftr p{font-size:13px;color:var(--text3)}
.ftr a{color:var(--tg);text-decoration:none;font-weight:500}

/* Responsive */
@media(max-width:768px){
  .hdr{padding:12px 16px}
  .tg-btn span{display:none}
  .main{padding:20px 12px 36px}
  .feats{grid-template-columns:1fr;gap:10px}
  .pi{flex-direction:column;gap:8px}
  .po-btn{width:60px;height:60px}
  .po-btn svg{width:26px;height:26px}
}
::-webkit-scrollbar{width:5px}
::-webkit-scrollbar-track{background:var(--bg)}
::-webkit-scrollbar-thumb{background:var(--text3);border-radius:3px}
</style>
</head>
<body>
<div class="bg-anim"><div class="orb o1"></div><div class="orb o2"></div><div class="orb o3"></div></div>

<header class="hdr">
  <div class="logo"><span class="logo-i">▶</span><span class="logo-t">StreamPlayer</span></div>
  <a href="https://t.me/the_developer_harsh" target="_blank" class="tg-btn">
    <svg viewBox="0 0 24 24" fill="currentColor"><path d="M11.944 0A12 12 0 0 0 0 12a12 12 0 0 0 12 12 12 12 0 0 0 12-12A12 12 0 0 0 12 0a12 12 0 0 0-.056 0zm4.962 7.224c.1-.002.321.023.465.14a.506.506 0 0 1 .171.325c.016.093.036.306.02.472-.18 1.898-.962 6.502-1.36 8.627-.168.9-.499 1.201-.82 1.23-.696.065-1.225-.46-1.9-.902-1.056-.693-1.653-1.124-2.678-1.8-1.185-.78-.417-1.21.258-1.91.177-.184 3.247-2.977 3.307-3.23.007-.032.014-.15-.056-.212s-.174-.041-.249-.024c-.106.024-1.793 1.14-5.061 3.345-.48.33-.913.49-1.302.48-.428-.008-1.252-.241-1.865-.44-.752-.245-1.349-.374-1.297-.789.027-.216.325-.437.893-.663 3.498-1.524 5.83-2.529 6.998-3.014 3.332-1.386 4.025-1.627 4.476-1.635z"/></svg>
    <span>@the_developer_harsh</span>
  </a>
</header>

<main class="main">
  <div class="pc">
    <div class="glow"></div>
    <div class="pw">
      <video id="vp" controls controlsList="nodownload noremoteplayback" disablePictureInPicture
        oncontextmenu="return false" playsinline preload="metadata">
        <source src="{{STREAM_URL}}" type="video/mp4">
      </video>
      <div class="po" id="po">
        <button class="po-btn" id="pb"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg></button>
        <p class="po-t">Click to Play</p>
      </div>
    </div>
    <div class="pi">
      <div class="pi-l"><span class="dot"></span><span>Stream Only — No Download</span></div>
      <span class="badge">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
        Protected
      </span>
    </div>
  </div>
  <div class="feats">
    <div class="fc"><div class="fc-i">🔒</div><h3>No Download</h3><p>Stream-only, protected content</p></div>
    <div class="fc"><div class="fc-i">⚡</div><h3>Fast Streaming</h3><p>Direct from Telegram servers</p></div>
    <div class="fc"><div class="fc-i">📱</div><h3>All Devices</h3><p>Mobile, tablet & desktop</p></div>
  </div>
</main>

<footer class="ftr"><p>Built with ❤️ by <a href="https://t.me/the_developer_harsh" target="_blank">@the_developer_harsh</a></p></footer>

<script>
(function(){
  var v=document.getElementById('vp'),o=document.getElementById('po');
  o.addEventListener('click',function(){v.play().then(function(){o.classList.add('hid')}).catch(function(){o.classList.add('hid')})});
  v.addEventListener('ended',function(){o.classList.remove('hid')});
  document.addEventListener('contextmenu',function(e){e.preventDefault()});
  document.addEventListener('keydown',function(e){
    if((e.ctrlKey&&e.key==='s')||(e.ctrlKey&&e.shiftKey&&(e.key==='I'||e.key==='i'))||(e.ctrlKey&&(e.key==='u'||e.key==='U'))||e.key==='F12'){e.preventDefault()}
  });
  document.addEventListener('dragstart',function(e){e.preventDefault()});
})();
</script>
</body>
</html>"""


# ============================================
#  WEB SERVER — STREAMING HANDLERS
# ============================================

async def home_handler(request: web.Request):
    html = (
        "<html><body style='background:#0a0a0f;color:#e8e8ed;font-family:Inter,sans-serif;"
        "display:flex;align-items:center;justify-content:center;min-height:100vh;text-align:center'>"
        "<div><h1>🎬 StreamPlayer Bot</h1>"
        "<p style='color:#8b8b9e;margin-top:12px'>Send a video to "
        "<a href='https://t.me/efnijef_bot' style='color:#2AABEE'>@efnijef_bot</a>"
        " to get a streaming link!</p></div></body></html>"
    )
    return web.Response(text=html, content_type="text/html")


async def watch_handler(request: web.Request):
    uid = request.match_info["uid"]
    info = file_db.get(uid)
    if not info:
        return web.Response(status=404, text="❌ Video not found")

    html = PLAYER_HTML.replace("{{STREAM_URL}}", f"/stream/{uid}")
    html = html.replace("{{FILE_NAME}}", info["file_name"])
    return web.Response(text=html, content_type="text/html")


async def stream_handler(request: web.Request):
    uid = request.match_info["uid"]
    info = file_db.get(uid)
    if not info:
        return web.Response(status=404, text="File not found")

    try:
        message = await bot.get_messages(info["chat_id"], info["message_id"])
    except Exception as e:
        log.error(f"get_messages failed: {e}")
        return web.Response(status=500, text="Cannot access video")

    if not message or message.empty:
        return web.Response(status=404, text="Message deleted")

    file_size = info["file_size"]
    mime_type = info["mime_type"]
    range_header = request.headers.get("Range")

    if range_header:
        # Parse "bytes=start-end"
        range_str = range_header.replace("bytes=", "")
        parts = range_str.split("-")
        start = int(parts[0]) if parts[0] else 0
        end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
        end = min(end, file_size - 1)
        content_length = end - start + 1

        # Telegram chunks are 1MB each
        offset = start // CHUNK_SIZE
        first_skip = start % CHUNK_SIZE
        num_chunks = math.ceil((end + 1) / CHUNK_SIZE) - offset

        response = web.StreamResponse(
            status=206,
            headers={
                "Content-Type": mime_type,
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Content-Length": str(content_length),
                "Accept-Ranges": "bytes",
                "Content-Disposition": "inline",
                "Cache-Control": "no-store",
            },
        )
        await response.prepare(request)

        bytes_sent = 0
        try:
            async for chunk in bot.stream_media(message, offset=offset, limit=num_chunks):
                if first_skip > 0:
                    chunk = chunk[first_skip:]
                    first_skip = 0

                remaining = content_length - bytes_sent
                if len(chunk) > remaining:
                    chunk = chunk[:remaining]

                if chunk:
                    await response.write(chunk)
                    bytes_sent += len(chunk)

                if bytes_sent >= content_length:
                    break
        except ConnectionResetError:
            pass

        return response
    else:
        # Full file — no range
        response = web.StreamResponse(
            status=200,
            headers={
                "Content-Type": mime_type,
                "Content-Length": str(file_size),
                "Accept-Ranges": "bytes",
                "Content-Disposition": "inline",
            },
        )
        await response.prepare(request)

        try:
            async for chunk in bot.stream_media(message):
                await response.write(chunk)
        except ConnectionResetError:
            pass

        return response


# ============================================
#  MAIN — Start bot + web server
# ============================================

async def main():
    # Start Pyrogram bot
    await bot.start()
    me = await bot.get_me()
    log.info(f"✅ Bot started: @{me.username}")

    # Start aiohttp web server
    app = web.Application(client_max_size=0)
    app.router.add_get("/", home_handler)
    app.router.add_get("/watch/{uid}", watch_handler)
    app.router.add_get("/stream/{uid}", stream_handler)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    log.info(f"✅ Server on port {PORT}")
    log.info(f"🌐 Base URL: {BASE_URL}")

    # Keep alive forever
    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, SystemExit):
        log.info("Shutting down...")
    finally:
        await bot.stop()
        await runner.cleanup()


if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    try:
        loop.run_until_complete(main())
    except KeyboardInterrupt:
        pass
