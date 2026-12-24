"""Bound audio expansion before handing samples to the model."""

import os
from array import array
from dataclasses import dataclass

import av
import numpy as np

RATE = 16000


class InvalidAudio(Exception):
    pass


class AudioTooLong(Exception):
    pass


def decode(source, seconds):
    samples = array("h")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)

    def append(frame):
        for chunk in resampler.resample(frame):
            if len(samples) + chunk.samples > seconds * RATE:
                raise AudioTooLong
            samples.frombytes(chunk.to_ndarray().tobytes())

    try:
        with av.open(
            source, mode="r", options={"protocol_whitelist": "pipe"}
        ) as container:
            if not container.streams.audio:
                raise InvalidAudio
            for frame in container.decode(audio=0):
                append(frame)
            append(None)
    except (av.FFmpegError, ValueError, EOFError) as exc:
        raise InvalidAudio from exc
    if not samples:
        raise InvalidAudio
    return np.frombuffer(samples, dtype=np.int16).astype(np.float32) / 32768


@dataclass
class Transcript:
    language: str
    duration: float
    segments: list[dict]

    @property
    def text(self):
        return "".join(s["text"] for s in self.segments).strip()

    def subtitles(self, vtt=False):
        def stamp(seconds):
            minutes, ms = divmod(round(seconds * 1000), 60000)
            hours, minutes = divmod(minutes, 60)
            return f"{hours:02}:{minutes:02}:{ms // 1000:02}{'.' if vtt else ','}{ms % 1000:03}"

        result = ["WEBVTT\n\n"] if vtt else []
        for i, s in enumerate(self.segments, 1):
            result.append(
                f"{i}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text'].strip()}\n\n"
            )
        return "".join(result)


class Engine:
    def __init__(self):
        from faster_whisper import WhisperModel

        self.model = WhisperModel(
            os.getenv("MODEL_SIZE", "small"),
            device=os.getenv("DEVICE", "auto"),
            compute_type=os.getenv("COMPUTE_TYPE", "default"),
        )

    def __call__(self, source, seconds, language, task):
        audio = decode(source, seconds)
        segments, info = self.model.transcribe(
            audio, language=language, task=task, vad_filter=True
        )
        return Transcript(
            info.language,
            round(len(audio) / RATE, 3),
            [
                {"start": round(s.start, 3), "end": round(s.end, 3), "text": s.text}
                for s in segments
            ],
        )
