import edge_tts


class TTSEngine:
    async def synthesize_to_mp3(self, text: str, voice: str, output_mp3_path: str) -> None:
        raise RuntimeError("TTS engine sozlanmagan")


class EdgeTTSEngine(TTSEngine):
    def _map_voice(self, voice: str) -> str:
        v = (voice or "").strip().lower()
        if v.startswith("uz-uz-"):
            return voice
        if v == "female":
            return "uz-UZ-MadinaNeural"
        return "uz-UZ-SardorNeural"

    async def synthesize_to_mp3(self, text: str, voice: str, output_mp3_path: str) -> None:
        communicate = edge_tts.Communicate(text=text, voice=self._map_voice(voice))
        await communicate.save(output_mp3_path)


engine: TTSEngine = EdgeTTSEngine()
