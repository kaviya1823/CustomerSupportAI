// MobileSupport AI Voice Capture Service

const VoiceService = {
  mediaRecorder: null,
  audioChunks: [],
  isRecording: false,
  stream: null,

  /**
   * Requests audio hardware permissions and starts recording session.
   * @param {function} onStartCallback - Executed when hardware begins recording.
   * @param {function} onStopCallback - Executed with the final audio blob.
   */
  async start(onStartCallback, onStopCallback) {
    if (this.isRecording) return;
    
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      this.audioChunks = [];
      
      // Determine browser support format
      let options = { mimeType: 'audio/webm' };
      if (!MediaRecorder.isTypeSupported('audio/webm')) {
        options = { mimeType: 'audio/ogg' };
      }
      if (!MediaRecorder.isTypeSupported('audio/ogg')) {
        options = {}; // Browser default
      }

      this.mediaRecorder = new MediaRecorder(this.stream, options);
      
      this.mediaRecorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          this.audioChunks.push(event.data);
        }
      };

      this.mediaRecorder.onstop = () => {
        // Collect recorded segments and construct a file Blob
        const mimeType = this.mediaRecorder.mimeType || 'audio/webm';
        const audioBlob = new Blob(this.audioChunks, { type: mimeType });
        if (onStopCallback) {
          onStopCallback(audioBlob);
        }
        this.cleanup();
      };

      this.mediaRecorder.start();
      this.isRecording = true;
      if (onStartCallback) onStartCallback();
      showToast("Microphone active. Recording spoken query...", "info");
    } catch (err) {
      console.error("Audio recording permission error:", err);
      showToast("Failed to access microphone. Please grant audio permissions.", "error");
      this.cleanup();
    }
  },

  /**
   * Stops the active MediaRecorder.
   */
  stop() {
    if (!this.isRecording || !this.mediaRecorder) return;
    try {
      this.mediaRecorder.stop();
      showToast("Voice recording completed. Processing...", "success");
    } catch (e) {
      console.error("Stop recording exception:", e);
    }
    this.isRecording = false;
  },

  /**
   * Releases hardware hardware resources and stop recording streams.
   */
  cleanup() {
    this.isRecording = false;
    if (this.stream) {
      this.stream.getTracks().forEach(track => track.stop());
      this.stream = null;
    }
    this.mediaRecorder = null;
  }
};
