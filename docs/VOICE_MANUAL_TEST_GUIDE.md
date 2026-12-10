# KadaiMate – Manual Real Microphone Testing Guide (All 6 Languages)

## 1. Simulated Tests vs. Real Microphone Tests

| Test Category | What It Tests | Environment |
| :--- | :--- | :--- |
| **Automated Simulated Tests** (`backend/test_voice_multilingual.py`, `backend/test_final_e2e.py`) | Backend NLU parsing, `Decimal` quantity/price multiplication, unit extraction, `CORRECT_QUANTITY` confirmation, and TTS text formatting from **text strings**. | Automated Python / FastAPI against `kadaimate_test_db`. **Does not test browser audio capture or speech-to-text recognition.** |
| **Manual Real Microphone Tests** (This Guide) | Live hardware microphone capture, browser `SpeechRecognition` (`webkitSpeechRecognition` / Web Speech API), ambient noise handling, code-switching, UI listening/processing/speaking animations, and consecutive mic turns without page reload. | Real desktop/mobile browser (`Chrome` / `Edge` / Android Chrome) with microphone permission granted. |

---

## 2. Pre-Test Setup

1. Start the KadaiMate backend (`uvicorn backend.main:app --port 8000`) and open the app in **Google Chrome** or **Microsoft Edge** (Web Speech API requires Chrome/Edge or supported mobile browsers).
2. Sign in to your KadaiMate store account.
3. Click the floating **Microphone** button (or **Voice Assistant** in the sidebar) to open the Voice Assistant modal.
4. When prompted by the browser, click **Allow** for microphone access.
5. Verify the **listening animation** (pulsing concentric rings + active waveform bars) starts when you tap the mic button.

---

## 3. Per-Language Test Matrix

Select each language from the Voice Modal language selector and speak the commands naturally. Verify:
1. The live transcript captures the spoken numbers, units, and prices accurately.
2. The waveform switches to the **processing** animation while calling `/api/voice/command`.
3. The AI Reply Card and spoken TTS response match the expected action, unit, and total amount.

### A. English (`en-IN`)
| Test Type | Spoken Phrase | Expected Outcome |
| :--- | :--- | :--- |
| Whole quantity + unit | *"Add 5 kg rice"* | `ADD_STOCK`: item `rice`, qty `5`, unit `kg`. |
| Grams unit | *"Sell 250 grams of sugar"* | `RECORD_SALE`: item `sugar`, qty `250`, unit `grams`/`g` (not silently converted to kg). |
| Decimal quantity | *"Add 1.5 litres of oil"* | `ADD_STOCK`: item `oil`, qty `1.5`, unit `litres`. |
| Per-unit price | *"Sell 2 packets at 45 rupees each"* | `RECORD_SALE`: qty `2`, `unit_price: 45.00`, `total_amount: 90.00`. |
| Bulk items + price | *"Add 10 items at 12 rupees each"* | `ADD_STOCK`: qty `10`, `unit_price: 12.00`, `total_amount: 120.00`. |
| Quantity correction | *"Correct the quantity from 5 to 8"* | `CORRECT_QUANTITY`: `requires_confirmation: true`, prompts confirmation for `8`. |

### B. Tamil (`ta-IN`)
| Test Type | Spoken Phrase | Expected Outcome |
| :--- | :--- | :--- |
| Whole quantity + unit | *"5 கிலோ அரிசி சேர்க்கவும்"* (5 kilo arisi serkkavum) | `ADD_STOCK`: rice/அரிசி, qty `5`, unit `kg`. |
| Grams unit | *"250 கிராம் சர்க்கரை விற்கவும்"* | `RECORD_SALE`: sugar/சர்க்கரை, qty `250`, unit `g`/`grams`. |
| Decimal quantity | *"1.5 லிட்டர் எண்ணெய் சேர்க்கவும்"* | `ADD_STOCK`: oil/எண்ணெய், qty `1.5`, unit `litres`. |
| Mixed-language (Tanglish) | *"2 packet biscuit 45 rupees each sell pannu"* | `RECORD_SALE`: qty `2`, `unit_price: 45.00`, `total_amount: 90.00`. |
| Quantity correction | *"அளவை 5 இலிருந்து 8 ஆக மாற்றவும்"* | `CORRECT_QUANTITY` asking confirmation for `8`. |

### C. Hindi (`hi-IN`)
| Test Type | Spoken Phrase | Expected Outcome |
| :--- | :--- | :--- |
| Whole quantity + unit | *"5 किलो चावल जोड़ें"* (5 kilo chawal jodein) | `ADD_STOCK`: rice/चावल, qty `5`, unit `kg`. |
| Grams unit | *"250 ग्राम चीनी बेचें"* | `RECORD_SALE`: sugar/चीनी, qty `250`, unit `g`/`grams`. |
| Decimal quantity | *"1.5 लीटर तेल जोड़ें"* | `ADD_STOCK`: oil/तेल, qty `1.5`, unit `litres`. |
| Mixed-language (Hinglish) | *"2 packet chai 45 rupaye each becho"* | `RECORD_SALE`: qty `2`, `unit_price: 45.00`, `total_amount: 90.00`. |
| Quantity correction | *"मात्रा 5 से 8 कर दें"* | `CORRECT_QUANTITY` asking confirmation for `8`. |

### D. Telugu (`te-IN`)
| Test Type | Spoken Phrase | Expected Outcome |
| :--- | :--- | :--- |
| Whole quantity + unit | *"5 కిలోల బియ్యం జోడించండి"* | `ADD_STOCK`: rice/బియ్యం, qty `5`, unit `kg`. |
| Grams unit | *"250 గ్రాముల చక్కెర అమ్మండి"* | `RECORD_SALE`: sugar/చక్కెర, qty `250`, unit `g`/`grams`. |
| Decimal quantity | *"1.5 లీటర్ల నూనె జోడించండి"* | `ADD_STOCK`: oil/నూనె, qty `1.5`, unit `litres`. |
| Mixed-language + price | *"2 packet lu 45 rupees each sell cheyyandi"* | `RECORD_SALE`: qty `2`, `unit_price: 45.00`, `total_amount: 90.00`. |
| Quantity correction | *"పరిమాణాన్ని 5 నుండి 8 కు మార్చండి"* | `CORRECT_QUANTITY` asking confirmation for `8`. |

### E. Malayalam (`ml-IN`)
| Test Type | Spoken Phrase | Expected Outcome |
| :--- | :--- | :--- |
| Whole quantity + unit | *"5 കിലോ അരി ചേർക്കുക"* | `ADD_STOCK`: rice/അരി, qty `5`, unit `kg`. |
| Grams unit | *"250 ഗ്രാം പഞ്ചസാര വിൽക്കുക"* | `RECORD_SALE`: sugar/പഞ്ചസാര, qty `250`, unit `g`/`grams`. |
| Decimal quantity | *"1.5 ലിറ്റർ എണ്ണ ചേർക്കുക"* | `ADD_STOCK`: oil/എണ്ണ, qty `1.5`, unit `litres`. |
| Mixed-language + price | *"2 packet 45 rupees each sell cheyyu"* | `RECORD_SALE`: qty `2`, `unit_price: 45.00`, `total_amount: 90.00`. |
| Quantity correction | *"അളവ് 5 ൽ നിന്ന് 8 ആക്കി മാറ്റുക"* | `CORRECT_QUANTITY` asking confirmation for `8`. |

### F. Kannada (`kn-IN`)
| Test Type | Spoken Phrase | Expected Outcome |
| :--- | :--- | :--- |
| Whole quantity + unit | *"5 ಕೆಜಿ ಅಕ್ಕಿ ಸೇರಿಸಿ"* | `ADD_STOCK`: rice/ಅಕ್ಕಿ, qty `5`, unit `kg`. |
| Grams unit | *"250 ಗ್ರಾಂ ಸಕ್ಕರೆ ಮಾರಾಟ ಮಾಡಿ"* | `RECORD_SALE`: sugar/ಸಕ್ಕರೆ, qty `250`, unit `g`/`grams`. |
| Decimal quantity | *"1.5 ಲೀಟರ್ ಎಣ್ಣೆ ಸೇರಿಸಿ"* | `ADD_STOCK`: oil/ಎಣ್ಣೆ, qty `1.5`, unit `litres`. |
| Mixed-language + price | *"2 packet 45 rupees each sell maadi"* | `RECORD_SALE`: qty `2`, `unit_price: 45.00`, `total_amount: 90.00`. |
| Quantity correction | *"ಪ್ರಮಾಣವನ್ನು 5 ರಿಂದ 8 ಕ್ಕೆ ಬದಲಾಯಿಸಿ"* | `CORRECT_QUANTITY` asking confirmation for `8`. |

---

## 4. Consecutive Microphone Usage Check (No Page Refresh)

1. Without closing or refreshing the browser tab, tap the **Microphone** button and speak Command 1 (e.g., *"Add 5 kg rice"*).
2. Wait for the TTS spoken response to finish.
3. Immediately tap the **Microphone** button a second time and speak Command 2 (e.g., *"Sell 2 packets at 45 each"*).
4. Tap the **Microphone** button a third time and speak Command 3 (e.g., *"Correct the quantity from 5 to 8"*).
5. **Pass Criteria**: Every consecutive tap starts listening cleanly, displays live transcript, shows the processing animation, speaks the reply, and never requires refreshing the page.
