# Egg Personal AI Agent

## Quick Start

### Step 1 — Google Colab (run once per session)
1. Open `egg.ipynb` in Colab on an H100/T4 GPU
2. Run all existing cells (loads Qwen3.5-9B with LoRA)
3. Copy the code from `colab_server.py` into **4 new cells** at the bottom and run them
4. Add your ngrok token: **Colab → Secrets (left sidebar) → NGROK_TOKEN**
5. The last cell prints a public URL like `https://abc123.ngrok-free.app` — **copy it**

### Step 2 — Local Mac (one-time setup)
```bash
cd ~/Documents/Master\ Antigravity/Egg
pip install -r requirements.txt
```

### Step 3 — Start the local server
```bash
cd ~/Documents/Master\ Antigravity/Egg/agent
python egg_server.py
```

### Step 4 — Open the dashboard
Open [http://localhost:7860](http://localhost:7860) in your browser.
Paste your ngrok URL into the **Colab Endpoint** field and hit ⚡.

---

## Project Structure

```
Egg/
├── egg.ipynb                    # Colab: model loading + LoRA training
├── colab_server.py              # Colab: FastAPI/ngrok inference server cells
├── requirements.txt             # Mac: Python dependencies
├── persona_training_template.py # Fill in your own Q&A examples → train egg-persona
│
├── agent/
│   ├── egg_agent.py             # Core agent loop
│   ├── egg_server.py            # Local FastAPI bridge (port 7860)
│   ├── config/
│   │   ├── SOUL.md              # Egg's principles (edit freely)
│   │   ├── IDENTITY.md          # Egg's persona (edit freely)
│   │   └── USER.md              # Your profile (update this!)
│   ├── memory/
│   │   └── MEMORY.md            # Persistent memory (auto-updated)
│   └── tools/
│       └── file_tool.py         # Sandboxed file reading
│
└── dashboard/
    ├── index.html               # UI
    ├── style.css
    └── app.js
```

---

## Environment Variable
```bash
export EGG_COLAB_URL=https://your-ngrok-url.ngrok-free.app
```

Or paste it directly in the dashboard's **Colab Endpoint** field.

---

## Modes

| Mode | Temp | Tokens | Use for |
|------|------|--------|---------|
| ⚡ Fast | 0.30 | 256 | Quick answers, commands |
| 🧠 Thinking | 0.70 | 1024 | Analysis, planning |
| 💻 Coding | 0.20 | 2048 | Code generation |

---

## Training Your Persona Adapter
1. Edit `persona_training_template.py` — add 50+ (user, Egg) conversation pairs in **your voice**
2. Run: `python persona_training_template.py` → generates `egg_persona_dataset.jsonl`
3. Upload that file to Colab and run the training cells in `egg.ipynb`
4. Adapter saved to: `/content/drive/MyDrive/egg-adapters/egg-persona`
5. Select **egg-persona** from the dashboard adapter dropdown

---

## File Access Safety
Egg can only read files inside:
```
~/Documents/Master Antigravity/
```
Change this by setting: `export EGG_FILE_ROOT=/path/to/your/dir`
