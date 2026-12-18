# src/config.py

# Display name -> Google Play package ID (only the value after id= in the store URL)
APPS = {
    "whispr_flow": "com.wispr.flowapp",
    "otter_ai": "com.aisense.otter",
    "gboard": "com.google.android.inputmethod.latin",
    "superwhisper": "com.superultra.superwhisper",
    "willow": "com.willowvoice.android",
    "granola": "ai.granola",
    "grammarly": "com.grammarly.android.keyboard",
}

REVIEWS_PER_APP = 300   # keep modest for a first run
LANG = "en"
COUNTRY = "us"