import os
from gtts import gTTS
import speech_recognition as sr
from config.settings import logger

# Try importing pydub for audio conversion
try:
    from pydub import AudioSegment
    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False
    logger.warning("Pydub is not installed. Audio conversion from non-WAV formats may fail if ffmpeg is missing.")

def convert_to_wav(input_path: str) -> str:
    """Converts non-WAV audio files to WAV format using pydub if available."""
    if not PYDUB_AVAILABLE:
        raise ImportError("pydub is not installed. Cannot convert audio to WAV format.")
    
    file_ext = os.path.splitext(input_path)[1].lower()
    if file_ext == ".wav":
        return input_path
        
    wav_path = os.path.splitext(input_path)[0] + "_converted.wav"
    logger.info(f"Converting audio file {input_path} to WAV at {wav_path} using pydub...")
    
    try:
        # Load audio based on extension
        if file_ext == ".mp3":
            audio = AudioSegment.from_mp3(input_path)
        elif file_ext in [".webm", ".ogg", ".aac", ".m4a"]:
            # Default to auto-detecting format
            audio = AudioSegment.from_file(input_path)
        else:
            audio = AudioSegment.from_file(input_path)
            
        audio.export(wav_path, format="wav")
        logger.info("Audio conversion completed successfully.")
        return wav_path
    except Exception as e:
        logger.error(f"Failed to convert audio file to WAV: {str(e)}", exc_info=True)
        raise e

def speech_to_text(audio_file_path: str) -> str:
    """
    Transcribes an audio file into text using Google Speech Recognition.
    Converts to WAV if needed.
    """
    logger.info(f"Transcribing audio file: {audio_file_path}")
    wav_path = audio_file_path
    temp_converted = False

    try:
        # Convert to WAV if not already WAV
        if not audio_file_path.endswith(".wav"):
            try:
                wav_path = convert_to_wav(audio_file_path)
                temp_converted = (wav_path != audio_file_path)
            except Exception as conv_err:
                logger.warning(f"Audio conversion failed, trying to read original file directly: {str(conv_err)}")
                wav_path = audio_file_path

        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_path) as source:
            logger.info("Reading audio data...")
            audio_data = recognizer.record(source)
            
        logger.info("Sending request to Google Speech Recognition API...")
        text = recognizer.recognize_google(audio_data)
        logger.info(f"Speech successfully transcribed: '{text}'")
        return text

    except sr.UnknownValueError:
        logger.warning("Google Speech Recognition could not understand the audio.")
        raise ValueError("Could not understand the audio speech. Please try speaking clearer.")
    except sr.RequestError as re:
        logger.error(f"Could not request results from Google Speech Recognition service: {str(re)}")
        raise RuntimeError("Speech Recognition API is currently unavailable. Please type your query.")
    except Exception as e:
        logger.error(f"Unexpected error in speech_to_text service: {str(e)}", exc_info=True)
        raise e
    finally:
        # Clean up temporary converted file if created
        if temp_converted and os.path.exists(wav_path):
            try:
                os.remove(wav_path)
                logger.info(f"Cleaned up temporary WAV file: {wav_path}")
            except Exception as e:
                logger.warning(f"Failed to clean up temporary file {wav_path}: {str(e)}")

def text_to_speech(text: str, output_path: str) -> str:
    """
    Converts text to speech using Google Text-to-Speech (gTTS) and saves as MP3.
    Returns the absolute or relative path to the generated audio file.
    """
    logger.info(f"Converting text to speech: '{text[:50]}...' -> {output_path}")
    try:
        # Check if parent directories exist
        parent_dir = os.path.dirname(output_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
            
        tts = gTTS(text=text, lang="en", slow=False)
        tts.save(output_path)
        logger.info(f"TTS audio saved successfully at: {output_path}")
        return output_path
    except Exception as e:
        logger.error(f"Error in text_to_speech service: {str(e)}", exc_info=True)
        raise RuntimeError(f"Text-to-Speech generation failed: {str(e)}")
