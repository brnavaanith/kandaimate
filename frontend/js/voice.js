/**
 * KadaiMate - Voice Assistant Module (Enhanced)
 * Multilingual Speech Recognition (Web Speech API) & Speech Synthesis (TTS)
 * Covers Tamil (ta-IN), Hindi (hi-IN), English (en-IN), Telugu (te-IN),
 * Malayalam (ml-IN), and Kannada (kn-IN).
 * Features:
 * - Clean session reset for every new interaction
 * - Concurrency lock to prevent duplicate requests
 * - No bleed-over from previous interactions
 * - Dynamic language switching inside the modal
 * - Audio visualizer and animated state indicators
 */

const VoiceAssistant = {
  recognition: null,
  isListening: false,
  isProcessing: false,
  isSpeaking: false,
  synth: window.speechSynthesis,
  sessionCounter: 0,
  currentTranscript: '',
  hasSubmittedCurrentSession: false,

  locales: {
    en: 'en-IN',
    ta: 'ta-IN',
    hi: 'hi-IN',
    te: 'te-IN',
    ml: 'ml-IN',
    kn: 'kn-IN'
  },

  init() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRecognition) {
      this.recognition = new SpeechRecognition();
      this.recognition.continuous = false; // Single command per interaction
      this.recognition.interimResults = true;
      this.recognition.maxAlternatives = 1;

      this.recognition.onstart = () => {
        this.isListening = true;
        this.hasSubmittedCurrentSession = false;
        this.updateUIListening(true);
      };

      this.recognition.onresult = (event) => {
        let interimTranscript = '';
        let finalTranscript = '';

        for (let i = event.resultIndex; i < event.results.length; ++i) {
          const piece = event.results[i][0].transcript;
          if (event.results[i].isFinal) {
            finalTranscript += piece;
          } else {
            interimTranscript += piece;
          }
        }

        const combined = (finalTranscript || interimTranscript).trim();
        if (combined) {
          this.currentTranscript = combined;
          this.onTranscriptUpdate(combined);
        }
      };

      this.recognition.onerror = (event) => {
        console.warn('Speech recognition notice:', event.error);
        this.isListening = false;
        this.updateUIListening(false);
        const statusText = document.getElementById('voice-status-text');

        if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
          App.showToast('Microphone access denied. Please enable microphone permissions in your browser settings.');
          if (statusText) statusText.textContent = 'Microphone permission blocked. Type your command below.';
        } else if (event.error === 'audio-capture') {
          App.showToast('No microphone detected. Please connect a mic or type your command below.');
          if (statusText) statusText.textContent = 'No microphone detected. Type your command below.';
        } else if (event.error === 'network') {
          if (statusText) statusText.textContent = 'Voice network unavailable. Type your command below.';
        } else if (event.error === 'no-speech') {
          if (statusText) statusText.textContent = 'No speech detected. Tap mic to try again.';
        }
      };

      this.recognition.onend = () => {
        this.isListening = false;
        this.updateUIListening(false);

        // Submit recognized speech once cleanly
        if (!this.hasSubmittedCurrentSession && this.currentTranscript && this.currentTranscript.trim().length > 1) {
          this.hasSubmittedCurrentSession = true;
          this.submitVoiceCommand(this.currentTranscript);
        }
      };
    } else {
      console.warn('Web Speech API not supported on this browser. Fallback input available.');
    }
  },

  resetSession() {
    this.sessionCounter += 1;
    this.currentTranscript = '';
    this.hasSubmittedCurrentSession = false;
    this.isProcessing = false;

    // Cancel ongoing speech synthesis immediately
    if (this.synth) {
      try {
        this.synth.cancel();
      } catch (e) {
        console.warn('Error cancelling synth:', e);
      }
    }

    // Reset UI elements
    const transcriptEl = document.getElementById('voice-transcript');
    if (transcriptEl) {
      transcriptEl.innerHTML = `<span class="transcript-placeholder">${I18N.get('voiceHelp')}</span>`;
    }

    const replyBox = document.getElementById('voice-ai-reply');
    if (replyBox) {
      replyBox.style.display = 'none';
    }

    const replyText = document.getElementById('voice-reply-text');
    if (replyText) {
      replyText.textContent = '';
    }

    const statusText = document.getElementById('voice-status-text');
    if (statusText) {
      statusText.textContent = I18N.get('speakBtn');
    }

    const manualInput = document.getElementById('voice-manual-input');
    if (manualInput) {
      manualInput.value = '';
    }

    this.updateUIListening(false);
  },

  startListening() {
    this.resetSession();

    if (!this.recognition) {
      App.showToast('Microphone not supported on this browser. You can type commands below.');
      this.openVoiceModal();
      return;
    }

    const currentLang = I18N.currentLanguage;
    this.recognition.lang = this.locales[currentLang] || 'en-IN';

    try {
      this.openVoiceModal();
      this.recognition.start();
    } catch (e) {
      // If already started or browser state glitch, abort and restart
      try {
        this.recognition.abort();
        setTimeout(() => {
          try { this.recognition.start(); } catch (err) { console.error('Restart failed:', err); }
        }, 150);
      } catch (err) {
        console.error('Error starting recognition:', err);
      }
    }
  },

  stopListening() {
    if (this.recognition && this.isListening) {
      try {
        this.recognition.stop();
      } catch (e) {
        console.warn('Error stopping recognition:', e);
      }
    }
    this.isListening = false;
    this.updateUIListening(false);
  },

  toggleListening() {
    if (this.isListening) {
      this.stopListening();
    } else {
      this.startListening();
    }
  },

  openVoiceModal() {
    const modal = document.getElementById('voice-modal');
    if (modal) {
      modal.classList.add('active');
      this.updateModalLangBadge();
    }
  },

  closeVoiceModal() {
    const modal = document.getElementById('voice-modal');
    if (modal) {
      modal.classList.remove('active');
    }
    this.stopListening();
    if (this.synth) {
      try { this.synth.cancel(); } catch (e) {}
    }
  },

  changeLanguageFromModal(newLang) {
    if (this.locales[newLang]) {
      this.stopListening();
      I18N.setLanguage(newLang);
      const globalSelect = document.getElementById('global-lang-select');
      if (globalSelect) globalSelect.value = newLang;
      this.updateModalLangBadge();
      this.resetSession();
      // Restart listening in the new language
      setTimeout(() => this.startListening(), 100);
    }
  },

  updateModalLangBadge() {
    const langSelectModal = document.getElementById('voice-modal-lang-select');
    if (langSelectModal) {
      langSelectModal.value = I18N.currentLanguage;
    }
    const langBadge = document.getElementById('voice-modal-lang');
    if (langBadge) {
      const langMap = { en: 'English', ta: 'தமிழ்', hi: 'हिन्दी', te: 'తెలుగు', ml: 'മലയാളം', kn: 'ಕನ್ನಡ' };
      langBadge.textContent = langMap[I18N.currentLanguage] || 'English';
    }
  },

  updateUIListening(listening) {
    const floatingBtn = document.getElementById('floating-mic-btn');
    const modalMicBtn = document.getElementById('modal-mic-btn');
    const waveform = document.getElementById('audio-waveform');
    const statusText = document.getElementById('voice-status-text');

    if (listening) {
      floatingBtn?.classList.add('listening');
      modalMicBtn?.classList.add('listening');
      waveform?.classList.add('listening');
      if (statusText) statusText.textContent = I18N.get('voiceListening');
    } else {
      floatingBtn?.classList.remove('listening');
      modalMicBtn?.classList.remove('listening');
      waveform?.classList.remove('listening');
      if (statusText && !this.isProcessing) {
        statusText.textContent = I18N.get('speakBtn');
      }
    }
  },

  onTranscriptUpdate(text) {
    const transcriptEl = document.getElementById('voice-transcript');
    if (transcriptEl) {
      transcriptEl.textContent = text;
    }
  },

  async submitVoiceCommand(text) {
    if (!text || !text.trim() || this.isProcessing) return;

    this.isProcessing = true;
    const currentSessionId = this.sessionCounter;

    const replyBox = document.getElementById('voice-ai-reply');
    const replyText = document.getElementById('voice-reply-text');
    const statusText = document.getElementById('voice-status-text');

    if (statusText) statusText.textContent = "Processing with AI...";
    const waveform = document.getElementById('audio-waveform');
    waveform?.classList.remove('listening', 'speaking');
    waveform?.classList.add('processing');

    try {
      const response = await API.processVoiceCommand(text.trim(), I18N.currentLanguage);
      
      // Prevent stale response if another session was started while in flight
      if (currentSessionId !== this.sessionCounter) {
        return;
      }

      if (response && response.success) {
        if (replyBox && replyText) {
          replyBox.style.display = 'block';
          replyText.textContent = response.speech_reply;
        }

        // Play localized audio response via Web Speech Synthesis (using natural TTS text if provided)
        const spokenText = response.tts_text || this.normalizeTextForTTS(response.speech_reply, I18N.currentLanguage);
        this.speak(spokenText, I18N.currentLanguage);

        // Auto refresh dashboard data if the action mutated the database
        if (["RECORD_SALE", "ADD_STOCK", "RECORD_EXPENSE", "ADD_CUSTOMER_CREDIT"].includes(response.detected_action)) {
          App.refreshAllData();
          App.showToast(response.speech_reply);
        }
      }
    } catch (err) {
      if (currentSessionId === this.sessionCounter && replyBox && replyText) {
        replyBox.style.display = 'block';
        replyText.textContent = "Could not process command: " + err.message;
      }
    } finally {
      this.isProcessing = false;
      waveform?.classList.remove('processing');
      if (statusText) statusText.textContent = I18N.get('speakBtn');
    }
  },

  normalizeTextForTTS(text, lang) {
    if (!text) return '';
    let out = String(text);
    // Strip Indian/international grouping commas inside numbers so TTS doesn't read commas
    out = out.replace(/(?<=\d),(?=\d{2,3}(?:,|\b|\.))/g, '');
    // Replace ₹ symbol with spoken currency word if any remain
    const rupeeWords = { en: 'rupees ', ta: 'ரூபாய் ', hi: 'रुपये ', te: 'రూపాయలు ', ml: 'രൂപ ', kn: 'ರೂಪಾಯಿ ' };
    out = out.replace(/₹\s*/g, rupeeWords[lang] || 'rupees ');
    return out;
  },

  speak(text, lang) {
    if (!this.synth) return;
    try {
      this.synth.cancel(); // Stop any overlapping audio
      const cleanText = this.normalizeTextForTTS(text, lang);
      const utterance = new SpeechSynthesisUtterance(cleanText);
      utterance.lang = this.locales[lang] || 'en-IN';
      utterance.rate = 0.95; // Clear natural retail cadence
      
      utterance.onstart = () => {
        this.isSpeaking = true;
        const waveform = document.getElementById('audio-waveform');
        waveform?.classList.add('speaking');
      };
      
      utterance.onend = () => {
        this.isSpeaking = false;
        const waveform = document.getElementById('audio-waveform');
        waveform?.classList.remove('speaking');
      };
      
      utterance.onerror = () => {
        this.isSpeaking = false;
        const waveform = document.getElementById('audio-waveform');
        waveform?.classList.remove('speaking');
      };

      this.synth.speak(utterance);
    } catch (e) {
      console.warn('Speech synthesis error:', e);
    }
  }
};
