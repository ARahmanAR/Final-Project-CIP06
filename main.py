
"""
Sky Relic Runner  ·  Enhanced Edition
======================================
Redesigned graphics, particles, procedural audio, visual polish.

Controls:
    A / ←       Move left
    D / →       Move right
    Space       Jump
    S / ↓       Slide
    Esc         Pause / resume
    R           Restart after game over
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Callable, Optional

try:
    from panda3d.core import (
        loadPrcFileData,
        AmbientLight, DirectionalLight, PointLight, Spotlight,
        LVector3f, LVector4f,
        Vec3, Vec4,
        NodePath,
        LPoint3f,
    )
    loadPrcFileData("", "win-size 1280 720")
    loadPrcFileData("", "window-title Sky Relic Runner")
    loadPrcFileData("", "framebuffer-multisample 1")
    loadPrcFileData("", "multisamples 4")
except ImportError:
    pass

try:
    from ursina import (
        Audio, Button, Entity, Text, Ursina,
        application, camera, color, destroy,
        lerp, mouse, time, window, scene,
        Vec2, Vec3 as UVec3,
        held_keys, invoke,
    )
    from ursina.shaders import lit_with_shadows_shader
except ImportError as exc:
    raise SystemExit(
        "Ursina is required.\nInstall: pip install ursina"
    ) from exc


# ─── palette ───────────────────────────────────────────────────────────────────
class P:
    """Central colour palette."""
    sky_top      = color.rgb(8,  12,  28)
    sky_horizon  = color.rgb(32, 48,  90)
    track_dark   = color.rgb(22, 26,  36)
    track_mid    = color.rgb(38, 44,  58)
    rail_cyan    = color.rgb(0,  210, 200)
    lane_gold    = color.rgb(255,200, 60)
    lane_glow    = color.rgb(255,230,100)
    barrier_red  = color.rgb(240, 55,  60)
    beam_amber   = color.rgb(255,170,  0)
    gap_void     = color.rgb(4,   6,  12)
    hazard_mgnt  = color.rgb(200, 30, 220)
    coin_gold    = color.rgb(255,215,  0)
    coin_shine   = color.rgb(255,240,160)
    player_body  = color.rgb(60, 140, 255)
    player_suit  = color.rgb(20,  80, 180)
    player_helm  = color.rgb(200,230,255)
    player_visor = color.rgb(0,  200, 255)
    particle_spark= color.rgb(255,220, 80)
    particle_trail= color.rgb(80, 160, 255)
    ground_grass = color.rgb(15,  80,  50)
    star_white   = color.rgb(220,230,255)
    rune_blue    = color.rgb(40, 140, 255)
    rune_glow    = color.rgb(100,200,255)


# ─── constants ─────────────────────────────────────────────────────────────────
LANE_WIDTH       = 2.4
LANE_X           = [-LANE_WIDTH, 0, LANE_WIDTH]
LANE_COUNT       = 3

PLAYER_Z         = -4.0
PLAYER_GROUND_Y  = 1.0

START_SPEED             = 8.0
MAX_SPEED               = 22.0
SPEED_INCREASE_PER_SEC  = 0.12

SEGMENT_LENGTH   = 16
VISIBLE_SEGMENTS = 10

COIN_VALUE       = 10
SCORE_PER_SECOND = 6

HIGH_SCORE_FILE  = Path("high_score.json")


# ─── procedural audio (pure Python, no files needed) ──────────────────────────
class ProceduralAudio:
    """
    Generates WAV bytes in-memory for each sound, writes to a temp file,
    then loads via Ursina Audio.  No external audio files required.
    """
    import struct, wave, tempfile, os

    _cache: dict[str, str] = {}

    @classmethod
    def _write_wav(cls, samples: list[float], rate: int = 44100) -> str:
        import struct, wave, tempfile
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp.close()
        with wave.open(tmp.name, "w") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            clamped = [max(-1.0, min(1.0, s)) for s in samples]
            data = struct.pack(f"<{len(clamped)}h",
                               *[int(s * 32767) for s in clamped])
            wf.writeframes(data)
        return tmp.name

    @classmethod
    def _envelope(cls, t: float, attack=0.01, decay=0.05,
                  sustain=0.7, release=0.15, duration=0.3) -> float:
        if t < attack:
            return t / attack
        t -= attack
        if t < decay:
            return 1.0 - (1.0 - sustain) * (t / decay)
        t -= decay
        hold = duration - attack - decay - release
        if t < hold:
            return sustain
        t -= hold
        if t < release:
            return sustain * (1.0 - t / release)
        return 0.0

    @classmethod
    def jump(cls) -> Optional[Audio]:
        if "jump" in cls._cache:
            return cls._load(cls._cache["jump"])
        rate, dur = 44100, 0.35
        n = int(rate * dur)
        samples = []
        for i in range(n):
            t = i / rate
            f = 260 + 520 * (t / dur) ** 0.5
            env = cls._envelope(t, 0.005, 0.02, 0.5, 0.2, dur)
            s = math.sin(2 * math.pi * f * t) * env
            s += 0.18 * math.sin(2 * math.pi * f * 2 * t) * env
            samples.append(s * 0.7)
        path = cls._write_wav(samples, rate)
        cls._cache["jump"] = path
        return cls._load(path)

    @classmethod
    def coin(cls) -> Optional[Audio]:
        if "coin" in cls._cache:
            return cls._load(cls._cache["coin"])
        rate, dur = 44100, 0.28
        n = int(rate * dur)
        samples = []
        freqs = [880, 1320, 1760]
        for i in range(n):
            t = i / rate
            env = cls._envelope(t, 0.003, 0.015, 0.4, 0.18, dur)
            s = sum(math.sin(2 * math.pi * f * t) / len(freqs) for f in freqs)
            samples.append(s * env * 0.65)
        path = cls._write_wav(samples, rate)
        cls._cache["coin"] = path
        return cls._load(path)

    @classmethod
    def hit(cls) -> Optional[Audio]:
        if "hit" in cls._cache:
            return cls._load(cls._cache["hit"])
        rate, dur = 44100, 0.45
        n = int(rate * dur)
        samples = []
        for i in range(n):
            t = i / rate
            env = cls._envelope(t, 0.003, 0.08, 0.3, 0.25, dur)
            noise = random.uniform(-1, 1) * 0.6
            rumble = math.sin(2 * math.pi * 55 * t) * 0.4
            samples.append((noise + rumble) * env * 0.8)
        path = cls._write_wav(samples, rate)
        cls._cache["hit"] = path
        return cls._load(path)

    @classmethod
    def game_over(cls) -> Optional[Audio]:
        if "game_over" in cls._cache:
            return cls._load(cls._cache["game_over"])
        rate, dur = 44100, 1.1
        n = int(rate * dur)
        samples = []
        for i in range(n):
            t = i / rate
            f = 440 * (1 - 0.55 * (t / dur) ** 0.6)
            env = cls._envelope(t, 0.01, 0.1, 0.5, 0.5, dur)
            s = math.sin(2 * math.pi * f * t)
            s += 0.3 * math.sin(2 * math.pi * f * 0.5 * t)
            samples.append(s * env * 0.65)
        path = cls._write_wav(samples, rate)
        cls._cache["game_over"] = path
        return cls._load(path)

    @classmethod
    def whoosh(cls) -> Optional[Audio]:
        """Wind whoosh for slide."""
        if "whoosh" in cls._cache:
            return cls._load(cls._cache["whoosh"])
        rate, dur = 44100, 0.22
        n = int(rate * dur)
        samples = []
        for i in range(n):
            t = i / rate
            env = cls._envelope(t, 0.01, 0.04, 0.35, 0.12, dur)
            noise = random.uniform(-1, 1)
            f = 600 + 400 * math.sin(math.pi * t / dur)
            tone  = math.sin(2 * math.pi * f * t) * 0.25
            samples.append((noise * 0.55 + tone) * env * 0.5)
        path = cls._write_wav(samples, rate)
        cls._cache["whoosh"] = path
        return cls._load(path)

    @classmethod
    def _load(cls, path: str) -> Optional[Audio]:
        try:
            return Audio(path, autoplay=False)
        except Exception:
            return None

    @classmethod
    def cleanup(cls) -> None:
        import os
        for path in cls._cache.values():
            try:
                os.unlink(path)
            except OSError:
                pass
        cls._cache.clear()


class SoundBoard:
    def __init__(self) -> None:
        self._sounds: dict[str, Optional[Audio]] = {}
        self._init()

    def _init(self) -> None:
        self._sounds = {
            "jump":      ProceduralAudio.jump(),
            "coin":      ProceduralAudio.coin(),
            "hit":       ProceduralAudio.hit(),
            "game_over": ProceduralAudio.game_over(),
            "whoosh":    ProceduralAudio.whoosh(),
        }

    def play(self, name: str) -> None:
        s = self._sounds.get(name)
        if s:
            try:
                s.play()
            except Exception:
                pass


# ─── particle system ───────────────────────────────────────────────────────────
class Particle:
    def __init__(self, pos, vel, col, life: float, size: float = 0.12) -> None:
        self.vel  = list(vel)
        self.life = life
        self.max_life = life
        self.entity = Entity(
            model="sphere", color=col,
            scale=size,
            position=pos,
        )

    def update(self) -> bool:
        self.life -= time.dt
        if self.life <= 0:
            destroy(self.entity)
            return False
        ratio = self.life / self.max_life
        self.entity.x += self.vel[0] * time.dt
        self.entity.y += self.vel[1] * time.dt
        self.entity.z += self.vel[2] * time.dt
        self.vel[1]   -= 4.0 * time.dt          # gravity
        # fade and shrink particle as it expires
        self.entity.scale = self.entity.scale_x * (0.2 + ratio * 0.8)
        return True


class ParticleSystem:
    def __init__(self) -> None:
        self.particles: list[Particle] = []

    def emit_sparks(self, pos, count: int = 10,
                    col=None, speed: float = 3.5) -> None:
        col = col or P.particle_spark
        for _ in range(count):
            angle = random.uniform(0, math.tau)
            elev  = random.uniform(-0.5, 1.0)
            v = [math.cos(angle) * speed * random.uniform(0.4, 1.0),
                 elev * speed,
                 math.sin(angle) * speed * random.uniform(0.4, 1.0)]
            life = random.uniform(0.25, 0.65)
            size = random.uniform(0.06, 0.18)
            self.particles.append(Particle(pos, v, col, life, size))

    def emit_trail(self, pos, count: int = 3) -> None:
        for _ in range(count):
            v = [random.uniform(-0.3, 0.3),
                 random.uniform(0.2, 1.2),
                 random.uniform(0.5, 2.0)]
            life = random.uniform(0.1, 0.28)
            self.particles.append(
                Particle(pos, v, P.particle_trail, life, 0.07))

    def emit_coin_burst(self, pos) -> None:
        self.emit_sparks(pos, count=12, col=P.coin_gold, speed=4.0)
        self.emit_sparks(pos, count=6,  col=P.coin_shine, speed=2.5)

    def emit_hit_explosion(self, pos) -> None:
        self.emit_sparks(pos, count=22, col=color.rgb(255, 80, 40), speed=6.0)
        self.emit_sparks(pos, count=10, col=color.white, speed=3.0)

    def update(self) -> None:
        self.particles = [p for p in self.particles if p.update()]

    def clear(self) -> None:
        for p in self.particles:
            destroy(p.entity)
        self.particles.clear()


# ─── environment / skybox ──────────────────────────────────────────────────────
class Environment:
    """Stars, floating rune pillars, fog strips, and distant mountains."""

    def __init__(self) -> None:
        self._entities: list[Entity] = []
        self._rune_pillars: list[Entity] = []
        self._star_entities: list[Entity] = []
        self._rune_phase: float = 0.0
        self._build()

    def _build(self) -> None:
        # ── ground plane ──────────────────────────────────────────────────────
        ground = Entity(
            model="plane",
            color=P.ground_grass,
            scale=(120, 1, 400),
            position=(0, -0.12, 80),
        )
        self._entities.append(ground)

        # ── distant mountain silhouettes ──────────────────────────────────────
        for i, (x, z, sx, sy) in enumerate([
            (-22, 60, 12, 8), (22, 60, 14, 9),
            (-14, 90, 10, 6), (14, 90, 11, 7),
            (0,  110, 16, 10),
        ]):
            m = Entity(
                model="cube",
                color=color.rgb(18 + i*2, 22 + i*2, 40 + i*3),
                scale=(sx, sy, 6),
                position=(x, sy * 0.5 - 0.1, z),
            )
            self._entities.append(m)

        # ── star field ────────────────────────────────────────────────────────
        for _ in range(180):
            x = random.uniform(-55, 55)
            y = random.uniform(12, 40)
            z = random.uniform(20, 160)
            sz = random.uniform(0.04, 0.14)
            s = Entity(
                model="sphere",
                color=P.star_white,
                scale=sz,
                position=(x, y, z),
            )
            self._star_entities.append(s)

        # ── side rune pillars ─────────────────────────────────────────────────
        for side in (-1, 1):
            for k in range(12):
                z = k * 14.0
                h = random.uniform(3.5, 7.0)
                pillar = Entity(
                    model="cube",
                    color=color.rgb(28, 34, 52),
                    scale=(0.55, h, 0.55),
                    position=(side * 7.2, h * 0.5, z),
                )
                # glowing top crystal
                crystal = Entity(
                    model="sphere",
                    color=P.rune_blue,
                    scale=0.38,
                    position=(side * 7.2, h + 0.22, z),
                )
                self._rune_pillars.append(crystal)
                self._entities.append(pillar)

        # ── fog / horizon strip ───────────────────────────────────────────────
        fog = Entity(
            model="cube",
            color=color.rgb(20, 30, 60),
            scale=(140, 5, 4),
            position=(0, 5, 145),
        )
        self._entities.append(fog)

    def update(self) -> None:
        self._rune_phase += time.dt * 1.8
        for i, crystal in enumerate(self._rune_pillars):
            pulse = 0.5 + 0.5 * math.sin(self._rune_phase + i * 0.65)
            r = int(40  + 60  * pulse)
            g = int(140 + 60  * pulse)
            b = int(255)
            crystal.color = color.rgb(r, g, b)
            crystal.scale = 0.28 + 0.12 * pulse

    def reset(self) -> None:
        pass  # static env; track recycling handles z scrolling

    def destroy_all(self) -> None:
        for e in self._entities + self._rune_pillars + self._star_entities:
            destroy(e)


# ─── lighting ──────────────────────────────────────────────────────────────────
def setup_lighting() -> None:
    """Adds ambient + directional + two coloured point lights."""
    try:
        from panda3d.core import AmbientLight, DirectionalLight, PointLight
        from ursina import color as uc
        from ursina import base

        al = AmbientLight("ambient")
        al.setColor(Vec4(0.18, 0.20, 0.30, 1))
        aln = base.render.attachNewNode(al)
        base.render.setLight(aln)

        dl = DirectionalLight("sun")
        dl.setColor(Vec4(0.7, 0.65, 0.85, 1))
        dln = base.render.attachNewNode(dl)
        dln.setHpr(45, -55, 0)
        base.render.setLight(dln)

        # Left rim – cool blue
        pl1 = PointLight("rim_left")
        pl1.setColor(Vec4(0.2, 0.4, 1.0, 1))
        pl1.setAttenuation((1, 0, 0.018))
        pln1 = base.render.attachNewNode(pl1)
        pln1.setPos(-8, 6, -6)
        base.render.setLight(pln1)

        # Right rim – warm gold
        pl2 = PointLight("rim_right")
        pl2.setColor(Vec4(1.0, 0.7, 0.2, 1))
        pl2.setAttenuation((1, 0, 0.018))
        pln2 = base.render.attachNewNode(pl2)
        pln2.setPos(8, 6, -6)
        base.render.setLight(pln2)
    except Exception:
        pass  # silently degrade if panda3d lighting API differs


# ─── player ────────────────────────────────────────────────────────────────────
class PlayerController:
    def __init__(self, sounds: SoundBoard, particles: ParticleSystem) -> None:
        self.sounds    = sounds
        self.particles = particles

        self.current_lane   = 1
        self.target_x       = LANE_X[1]
        self.vertical_vel   = 0.0
        self.is_jumping     = False
        self.is_sliding     = False
        self.slide_timer    = 0.0
        self.slide_duration = 0.72
        self._trail_timer   = 0.0
        self._bob_phase     = 0.0

        self.root = Entity(position=(self.target_x, PLAYER_GROUND_Y, PLAYER_Z))

        # ── body ──────────────────────────────────────────────────────────────
        self.body = Entity(parent=self.root, model="cube",
                           color=P.player_body,
                           scale=(0.7, 1.15, 0.65))
        # chest emblem
        Entity(parent=self.root, model="cube",
               color=P.player_visor,
               scale=(0.28, 0.28, 0.12), y=0.2, z=-0.34)
        # suit details – shoulder pads
        for sx in (-0.42, 0.42):
            Entity(parent=self.root, model="cube",
                   color=P.player_suit,
                   scale=(0.22, 0.22, 0.7), x=sx, y=0.35)
        # legs
        for lx in (-0.18, 0.18):
            Entity(parent=self.root, model="cube",
                   color=P.player_suit,
                   scale=(0.28, 0.55, 0.58), x=lx, y=-0.76)

        # ── helmet ────────────────────────────────────────────────────────────
        self.head = Entity(parent=self.root, model="sphere",
                           color=P.player_helm,
                           scale=0.48, y=0.85)
        # visor
        Entity(parent=self.root, model="cube",
               color=P.player_visor,
               scale=(0.35, 0.15, 0.12), y=0.88, z=-0.26)
        # antenna
        Entity(parent=self.root, model="cube",
               color=P.player_visor,
               scale=(0.04, 0.3, 0.04), y=1.22)

        # ── engine glow (behind player) ───────────────────────────────────────
        self.thruster = Entity(parent=self.root, model="sphere",
                               color=color.rgb(100, 180, 255),
                               scale=(0.22, 0.22, 0.28),
                               y=-0.2, z=0.38)

    def reset(self) -> None:
        self.current_lane = 1
        self.target_x     = LANE_X[1]
        self.root.position = (self.target_x, PLAYER_GROUND_Y, PLAYER_Z)
        self.vertical_vel  = 0.0
        self.is_jumping    = False
        self.is_sliding    = False
        self.slide_timer   = 0.0
        self.root.rotation  = (0, 0, 0)
        self.root.scale_y   = 1
        self._bob_phase     = 0.0

    def move_lane(self, direction: int) -> None:
        new = max(0, min(LANE_COUNT - 1, self.current_lane + direction))
        if new != self.current_lane:
            self.current_lane = new
            self.target_x     = LANE_X[self.current_lane]

    def jump(self) -> None:
        if not self.is_jumping and not self.is_sliding:
            self.is_jumping   = True
            self.vertical_vel = 8.5
            self.sounds.play("jump")
            self.particles.emit_sparks(
                (self.root.x, self.root.y - 0.4, self.root.z),
                count=8, col=P.particle_trail, speed=2.5)

    def slide(self) -> None:
        if not self.is_jumping and not self.is_sliding:
            self.is_sliding   = True
            self.slide_timer  = self.slide_duration
            self.root.scale_y = 0.52
            self.root.y       = PLAYER_GROUND_Y - 0.42
            self.sounds.play("whoosh")

    def update(self) -> None:
        # smooth lane transition
        self.root.x = lerp(self.root.x, self.target_x, min(1, time.dt * 13))

        # jump physics
        if self.is_jumping:
            self.vertical_vel -= 19.0 * time.dt
            self.root.y       += self.vertical_vel * time.dt
            if self.root.y <= PLAYER_GROUND_Y:
                self.root.y       = PLAYER_GROUND_Y
                self.vertical_vel = 0
                self.is_jumping   = False
                # landing dust
                self.particles.emit_sparks(
                    (self.root.x, PLAYER_GROUND_Y - 0.3, self.root.z),
                    count=6, col=color.rgb(180, 200, 220), speed=1.8)

        # slide timer
        if self.is_sliding:
            self.slide_timer -= time.dt
            if self.slide_timer <= 0:
                self.is_sliding   = False
                self.root.scale_y = 1
                self.root.y       = PLAYER_GROUND_Y

        # idle bob (only when grounded)
        if not self.is_jumping and not self.is_sliding:
            self._bob_phase += time.dt * 4.5
            self.root.y = PLAYER_GROUND_Y + math.sin(self._bob_phase) * 0.04

        # lean into lane change
        tilt = (self.target_x - self.root.x) * -9
        self.root.rotation_z = lerp(self.root.rotation_z, tilt, time.dt * 10)

        # thruster pulse
        phase = time.time() * 6
        self.thruster.color = color.rgb(
            int(80  + 40  * math.sin(phase)),
            int(160 + 40  * math.sin(phase + 1)),
            255,
        )
        self.thruster.scale = (
            0.18 + 0.06 * math.sin(phase),
            0.18 + 0.06 * math.sin(phase + 1),
            0.22 + 0.08 * math.sin(phase),
        )

        # movement trail
        self._trail_timer -= time.dt
        if self._trail_timer <= 0:
            self._trail_timer = 0.045
            self.particles.emit_trail(
                (self.root.x + random.uniform(-0.1, 0.1),
                 self.root.y + random.uniform(-0.3, 0.3),
                 self.root.z + 0.4))

    @property
    def height_state(self) -> str:
        if self.is_sliding:
            return "sliding"
        if self.root.y > PLAYER_GROUND_Y + 0.45:
            return "airborne"
        return "grounded"

    def destroy(self) -> None:
        destroy(self.root)


# ─── track ─────────────────────────────────────────────────────────────────────
class TrackManager:
    def __init__(self) -> None:
        self.segments: list[Entity] = []
        self.next_z = 0.0
        self._rune_tiles: list[tuple[Entity, float]] = []   # (entity, phase)
        self._rune_phase = 0.0
        self._build_initial()

    def _build_initial(self) -> None:
        for i in range(VISIBLE_SEGMENTS):
            self.segments.append(self._make_segment(i * SEGMENT_LENGTH))
        self.next_z = VISIBLE_SEGMENTS * SEGMENT_LENGTH

    def _make_segment(self, z: float) -> Entity:
        root = Entity()
        root.z = z

        # ── base slab ─────────────────────────────────────────────────────────
        Entity(parent=root, model="cube",
               color=P.track_dark,
               scale=(8.8, 0.20, SEGMENT_LENGTH), y=0)

        # ── panel texture strips ───────────────────────────────────────────────
        for row in range(int(SEGMENT_LENGTH / 2)):
            shade = color.rgb(28 + row % 3 * 4, 32 + row % 3 * 3, 46 + row % 3 * 5)
            Entity(parent=root, model="cube",
                   color=shade,
                   scale=(8.6, 0.02, 1.5),
                   position=(0, 0.11, -SEGMENT_LENGTH / 2 + row * 2.0))

        # ── side rails ────────────────────────────────────────────────────────
        for x in (-4.8, 4.8):
            Entity(parent=root, model="cube",
                   color=P.rail_cyan,
                   scale=(0.18, 0.45, SEGMENT_LENGTH),
                   position=(x, 0.30, 0))
            # rail glow strips
            Entity(parent=root, model="cube",
                   color=color.rgb(0, 255, 220),
                   scale=(0.06, 0.08, SEGMENT_LENGTH * 0.96),
                   position=(x, 0.54, 0))

        # ── lane dividers ─────────────────────────────────────────────────────
        for x in (-1.2, 1.2):
            for seg in range(int(SEGMENT_LENGTH / 1.8)):
                Entity(parent=root, model="cube",
                       color=P.lane_gold,
                       scale=(0.07, 0.05, 0.7),
                       position=(x, 0.13, -SEGMENT_LENGTH / 2 + seg * 1.8))

        # ── edge accent lights ────────────────────────────────────────────────
        for x in (-4.1, 4.1):
            for seg in range(int(SEGMENT_LENGTH / 4)):
                zpos = -SEGMENT_LENGTH / 2 + 2 + seg * 4.0
                Entity(parent=root, model="sphere",
                       color=P.rune_blue,
                       scale=0.10,
                       position=(x, 0.28, zpos))

        # ── outer walls (low barrier) ─────────────────────────────────────────
        for x in (-5.5, 5.5):
            Entity(parent=root, model="cube",
                   color=color.rgb(18, 22, 35),
                   scale=(0.35, 1.2, SEGMENT_LENGTH),
                   position=(x, 0.5, 0))

        return root

    def update(self, speed: float) -> None:
        for seg in self.segments:
            seg.z -= speed * time.dt
        for seg in self.segments:
            if seg.z < -SEGMENT_LENGTH * 2:
                seg.z = self.next_z
                self.next_z += SEGMENT_LENGTH

        # pulsing lane accent lights already handled per-entity via color cycling
        self._rune_phase += time.dt * 2.2

    def reset(self) -> None:
        for i, seg in enumerate(self.segments):
            seg.z = i * SEGMENT_LENGTH
        self.next_z = VISIBLE_SEGMENTS * SEGMENT_LENGTH


# ─── obstacles ─────────────────────────────────────────────────────────────────
class Obstacle:
    def __init__(self, kind: str, lane: int, z: float) -> None:
        self.kind   = kind
        self.lane   = lane
        self.base_x = LANE_X[lane]
        self.entity = self._create(z)
        self.phase  = random.random() * math.tau
        self._warning: Optional[Entity] = None
        self._make_warning(z)

    def _create(self, z: float) -> Entity:
        x = self.base_x
        if self.kind == "barrier":
            root = Entity(position=(x, 0.68, z))
            Entity(parent=root, model="cube",
                   color=P.barrier_red,
                   scale=(1.15, 1.05, 0.8))
            # X cross mark
            for angle in (45, -45):
                Entity(parent=root, model="cube",
                       color=color.rgb(255, 200, 200),
                       scale=(0.9, 0.12, 0.12),
                       rotation_z=angle)
            # hazard lights
            for hy in (0.5, -0.5):
                Entity(parent=root, model="sphere",
                       color=color.rgb(255, 255, 0),
                       scale=0.12, y=hy, z=-0.42)
            return root

        if self.kind == "low_beam":
            root = Entity(position=(x, 1.72, z))
            Entity(parent=root, model="cube",
                   color=P.beam_amber,
                   scale=(1.6, 0.38, 0.95))
            # glow strip under beam
            Entity(parent=root, model="cube",
                   color=color.rgb(255, 120, 0),
                   scale=(1.55, 0.08, 0.92), y=-0.24)
            for hx in (-0.7, 0.7):
                Entity(parent=root, model="sphere",
                       color=color.rgb(255, 200, 0),
                       scale=0.14, x=hx)
            return root

        if self.kind == "gap":
            root = Entity(position=(x, 0.06, z))
            Entity(parent=root, model="cube",
                   color=P.gap_void,
                   scale=(1.9, 0.28, 2.4))
            # void shimmer edges
            for edge_x in (-0.9, 0.9):
                Entity(parent=root, model="cube",
                       color=P.rune_blue,
                       scale=(0.06, 0.1, 2.35), x=edge_x)
            return root

        # moving_hazard
        root = Entity(position=(x, 0.95, z))
        Entity(parent=root, model="sphere",
               color=P.hazard_mgnt, scale=(0.82, 0.82, 0.82))
        Entity(parent=root, model="sphere",
               color=color.rgb(255, 80, 255), scale=(0.38, 0.38, 0.38))
        # orbit ring
        Entity(parent=root, model="cube",
               color=color.rgb(180, 0, 220),
               scale=(1.1, 0.07, 0.07), rotation_z=45)
        return root

    def _make_warning(self, z: float) -> None:
        """Floor arrow that fades as obstacle approaches."""
        self._warning = Entity(
            model="cube",
            color=color.rgb(255, 60, 60),
            scale=(0.5, 0.02, 0.5),
            position=(self.base_x, 0.21, z - 3.5),
        )

    def update(self, speed: float) -> None:
        self.entity.z -= speed * time.dt
        if self._warning:
            self._warning.z -= speed * time.dt

        self.phase += time.dt * 3.2
        if self.kind == "moving_hazard":
            self.entity.x = self.base_x + 0.55 * math.sin(self.phase)
            self.entity.rotation_y += 130 * time.dt
            self.entity.rotation_z += 60  * time.dt
        elif self.kind == "barrier":
            # slight hover bob
            self.entity.y = 0.68 + math.sin(self.phase * 1.3) * 0.06
        elif self.kind == "low_beam":
            # warning pulse colour
            pulse = 0.5 + 0.5 * math.sin(self.phase * 2.5)
            self.entity.color = color.rgb(
                int(255),
                int(100 + 70 * pulse),
                0,
            )

        # fade warning as it gets close
        if self._warning:
            dist = self._warning.z - PLAYER_Z
            if dist < 4:
                sc = max(0.01, dist / 4 * 0.5)
                self._warning.scale_x = sc
                self._warning.scale_z = sc

    def is_past(self) -> bool:
        return self.entity.z < PLAYER_Z - 9

    def collides_with(self, player: PlayerController) -> bool:
        if abs(self.entity.z - PLAYER_Z) >= 0.80:
            return False
        ex = self.entity.x
        if abs(ex - player.root.x) >= 0.92:
            return False
        state = player.height_state
        if self.kind == "low_beam":
            return state != "sliding"
        if self.kind == "gap":
            return state != "airborne"
        if self.kind == "barrier":
            return player.root.y < PLAYER_GROUND_Y + 1.05
        return True

    def destroy(self) -> None:
        destroy(self.entity)
        if self._warning:
            destroy(self._warning)


class ObstacleManager:
    def __init__(self) -> None:
        self.obstacles: list[Obstacle] = []
        self.spawn_timer = 0.0
        self.spawn_z     = 72.0
        self.last_lane: Optional[int] = None

    def reset(self) -> None:
        for o in self.obstacles:
            o.destroy()
        self.obstacles.clear()
        self.spawn_timer = 0.85
        self.last_lane   = None

    def update(self, speed: float, difficulty: float,
               player: PlayerController,
               on_hit: Callable[[], None],
               particles: ParticleSystem) -> None:
        self.spawn_timer -= time.dt
        if self.spawn_timer <= 0:
            self._spawn(difficulty)
            delay = random.uniform(1.0, 1.75)
            self.spawn_timer = max(0.5, delay - difficulty * 0.03)

        for obs in self.obstacles[:]:
            obs.update(speed)
            if obs.collides_with(player):
                particles.emit_hit_explosion(
                    (player.root.x, player.root.y, player.root.z))
                on_hit()
                return
            if obs.is_past():
                obs.destroy()
                self.obstacles.remove(obs)

    def _spawn(self, difficulty: float) -> None:
        lane = random.randrange(LANE_COUNT)
        if self.last_lane is not None and random.random() < 0.42:
            lane = random.choice([c for c in range(LANE_COUNT)
                                  if c != self.last_lane])
        kinds = ["barrier", "low_beam", "gap"]
        if difficulty > 3:
            kinds.append("moving_hazard")
        self.obstacles.append(Obstacle(random.choice(kinds), lane, self.spawn_z))
        self.last_lane = lane


# ─── coins ─────────────────────────────────────────────────────────────────────
class Coin:
    def __init__(self, lane: int, z: float, y: float = 1.35) -> None:
        self._phase = random.random() * math.tau
        self.root   = Entity(position=(LANE_X[lane], y, z))
        # main disc
        Entity(parent=self.root, model="sphere",
               color=P.coin_gold, scale=(0.34, 0.10, 0.34))
        # shine ring
        Entity(parent=self.root, model="cube",
               color=P.coin_shine,
               scale=(0.18, 0.04, 0.18), y=0.06)
        self.lane = lane

    def update(self, speed: float) -> None:
        self.root.z -= speed * time.dt
        self._phase += time.dt * 4.0
        self.root.rotation_y += 240 * time.dt
        # hover bob
        self.root.y += math.sin(self._phase) * 0.008

    def can_collect(self, player: PlayerController) -> bool:
        return (abs(self.root.z - PLAYER_Z)    < 0.82
                and abs(self.root.x - player.root.x) < 0.88
                and abs(self.root.y - player.root.y) < 1.15)

    def is_past(self) -> bool:
        return self.root.z < PLAYER_Z - 8

    def destroy(self) -> None:
        destroy(self.root)


class CoinManager:
    def __init__(self, sounds: SoundBoard, obstacles: ObstacleManager,
                 particles: ParticleSystem) -> None:
        self.sounds    = sounds
        self.obstacles = obstacles
        self.particles = particles
        self.coins: list[Coin] = []
        self.spawn_timer = 0.0
        self.spawn_z     = 70.0

    def reset(self) -> None:
        for c in self.coins:
            c.destroy()
        self.coins.clear()
        self.spawn_timer = 0.40

    def update(self, speed: float, player: PlayerController,
               on_collect: Callable[[], None]) -> None:
        self.spawn_timer -= time.dt
        if self.spawn_timer <= 0:
            self._spawn_line()
            self.spawn_timer = random.uniform(0.75, 1.30)

        for coin in self.coins[:]:
            coin.update(speed)
            if coin.can_collect(player):
                self.sounds.play("coin")
                self.particles.emit_coin_burst(
                    (coin.root.x, coin.root.y, coin.root.z))
                on_collect()
                coin.destroy()
                self.coins.remove(coin)
            elif coin.is_past():
                coin.destroy()
                self.coins.remove(coin)

    def _spawn_line(self) -> None:
        lane = random.randrange(LANE_COUNT)
        if self.obstacles.last_lane is not None and random.random() < 0.65:
            safe = [c for c in range(LANE_COUNT)
                    if c != self.obstacles.last_lane]
            lane = random.choice(safe)
        arc = random.choice(["ground", "arc"])
        n   = random.randint(3, 7)
        for i in range(n):
            y = 2.30 if arc == "arc" and i in (1, 2, 3) else 1.35
            self.coins.append(Coin(lane, self.spawn_z + i * 1.15, y))


# ─── UI ────────────────────────────────────────────────────────────────────────
BTN_GREEN = color.rgb(25, 140, 105)
BTN_RED   = color.rgb(145, 35, 45)

class UIManager:
    def __init__(self, game: "GameManager") -> None:
        self.game = game

        self.score_text = Text("", position=(-0.95, 0.46), scale=1.25,
                               origin=(0, 0), color=color.white)
        self.coin_text  = Text("", position=(-0.95, 0.40), scale=1.05,
                               origin=(0, 0), color=P.coin_gold)
        self.speed_text = Text("", position=(-0.95, 0.34), scale=0.88,
                               origin=(0, 0), color=P.rail_cyan)
        self.hi_text    = Text("", position=(0.55, 0.46), scale=0.92,
                               origin=(0, 0), color=color.azure)

        self.title   = Text("", origin=(0, 0), y=0.24, scale=2.1,
                            color=color.rgb(255, 240, 180), enabled=False)
        self.message = Text("", origin=(0, 0), y=0.04, scale=0.9,
                            color=color.white, enabled=False)

        self.start_btn   = Button(text="[PLAY]",
                                  scale=(0.24, 0.075), y=-0.20,
                                  color=BTN_GREEN,
                                  on_click=self.game.start_game, enabled=False)
        self.restart_btn = Button(text="[RESTART]",
                                  scale=(0.20, 0.068),
                                  x=-0.12, y=-0.22,
                                  color=BTN_GREEN,
                                  on_click=self.game.restart_game, enabled=False)
        self.quit_btn    = Button(text="[QUIT]",
                                  scale=(0.20, 0.068),
                                  x=0.12, y=-0.22,
                                  color=BTN_RED,
                                  on_click=application.quit, enabled=False)

    def update_hud(self, score: int, coins: int,
                   high_score: int, speed: float) -> None:
        self.score_text.text = f"Score:  {score:,}"
        self.coin_text.text  = f"Coins:  {coins}"
        self.speed_text.text = f"Speed:  {speed:.1f} m/s"
        self.hi_text.text    = f"Best:  {high_score:,}"

    def _hide(self) -> None:
        for w in (self.title, self.message,
                  self.start_btn, self.restart_btn, self.quit_btn):
            w.enabled = False

    def show_start(self) -> None:
        self._hide()
        self.title.text   = "Sky Relic Runner"
        self.message.text = (
            "Left/Right Arrow  or  A / D   -   change lane\n"
            "Space   -   jump          S   -   slide\n"
            "Collect coins and dodge all hazards\n\n"
            "Press Space or Enter to begin"
        )
        self.title.enabled     = True
        self.message.enabled   = True
        self.start_btn.enabled = True
        self.quit_btn.enabled  = True
        self.quit_btn.x        = 0
        mouse.locked           = False

    def show_playing(self) -> None:
        self._hide()
        mouse.locked = True

    def show_pause(self) -> None:
        self._hide()
        self.title.text   = ">>> PAUSED <<<"
        self.message.text = "Esc to resume  |  R to restart  |  Quit to exit"
        self.title.enabled       = True
        self.message.enabled     = True
        self.restart_btn.enabled = True
        self.quit_btn.enabled    = True
        self.restart_btn.x       = -0.12
        self.quit_btn.x          =  0.12
        mouse.locked             = False

    def show_game_over(self, score: int, high_score: int) -> None:
        self._hide()
        new_best = "  [NEW BEST!]" if score >= high_score else ""
        self.title.text   = "Run Ended"
        self.message.text = (
            f"Final score :  {score:,}{new_best}\n"
            f"Best score  :  {high_score:,}\n\n"
            "Press R to run again"
        )
        self.title.enabled       = True
        self.message.enabled     = True
        self.restart_btn.enabled = True
        self.quit_btn.enabled    = True
        self.restart_btn.x       = -0.12
        self.quit_btn.x          =  0.12
        mouse.locked             = False


# ─── game manager ──────────────────────────────────────────────────────────────
class GameManager:
    def __init__(self) -> None:
        self.state      = "start"
        self.speed      = START_SPEED
        self.score      = 0.0
        self.coins      = 0
        self.high_score = self._load_hs()

        self.sounds    = SoundBoard()
        self.particles = ParticleSystem()

        self.player    = PlayerController(self.sounds, self.particles)
        self.track     = TrackManager()
        self.env       = Environment()
        self.obstacles = ObstacleManager()
        self.coin_mgr  = CoinManager(self.sounds, self.obstacles, self.particles)
        self.ui        = UIManager(self)

        self._screen_shake = 0.0
        self._cam_base_pos = (0, 6.6, -13.5)
        self._cam_base_rot = 24

        self._setup_scene()
        self._reset_world()
        self.ui.show_start()

    # ── scene ─────────────────────────────────────────────────────────────────
    def _setup_scene(self) -> None:
        window.title      = "Sky Relic Runner  ·  Enhanced"
        window.borderless = False
        camera.position   = self._cam_base_pos
        camera.rotation_x = self._cam_base_rot
        camera.fov        = 74
        setup_lighting()

    # ── persistence ──────────────────────────────────────────────────────────
    def _load_hs(self) -> int:
        if not HIGH_SCORE_FILE.exists():
            return 0
        try:
            return int(json.loads(HIGH_SCORE_FILE.read_text()).get("high_score", 0))
        except Exception:
            return 0

    def _save_hs(self) -> None:
        try:
            HIGH_SCORE_FILE.write_text(
                json.dumps({"high_score": self.high_score}, indent=2))
        except OSError:
            pass

    # ── state ─────────────────────────────────────────────────────────────────
    def _reset_world(self) -> None:
        self.speed = START_SPEED
        self.score = 0.0
        self.coins = 0
        self.player.reset()
        self.track.reset()
        self.obstacles.reset()
        self.coin_mgr.reset()
        self.particles.clear()
        self._screen_shake = 0.0
        self.ui.update_hud(0, 0, self.high_score, START_SPEED)

    def start_game(self) -> None:
        self._reset_world()
        self.state = "playing"
        self.ui.show_playing()

    def restart_game(self) -> None:
        self.start_game()

    def pause_toggle(self) -> None:
        if self.state == "playing":
            self.state = "paused"
            self.ui.show_pause()
        elif self.state == "paused":
            self.state = "playing"
            self.ui.show_playing()

    def game_over(self) -> None:
        if self.state != "playing":
            return
        self.state      = "game_over"
        self._screen_shake = 0.55
        self.high_score = max(self.high_score, int(self.score))
        self._save_hs()
        self.sounds.play("hit")
        invoke(self.sounds.play, "game_over", delay=0.18)
        self.ui.show_game_over(int(self.score), self.high_score)

    def collect_coin(self) -> None:
        self.coins += 1
        self.score  += COIN_VALUE

    # ── per-frame ────────────────────────────────────────────────────────────
    def update(self) -> None:
        if self.state != "playing":
            # keep env animated even on pause/start screen
            self.env.update()
            return

        difficulty  = max(0.0, (self.speed - START_SPEED) / 2.0)
        self.speed  = min(MAX_SPEED, self.speed + SPEED_INCREASE_PER_SEC * time.dt)
        self.score += (SCORE_PER_SECOND + difficulty * 0.75) * time.dt

        self.player.update()
        self.track.update(self.speed)
        self.env.update()
        self.obstacles.update(
            self.speed, difficulty, self.player, self.game_over, self.particles)
        self.coin_mgr.update(self.speed, self.player, self.collect_coin)
        self.particles.update()
        self.ui.update_hud(int(self.score), self.coins,
                           self.high_score, self.speed)

        # screen-shake camera
        if self._screen_shake > 0:
            self._screen_shake -= time.dt * 2.5
            sx = random.uniform(-1, 1) * self._screen_shake * 0.35
            sy = random.uniform(-1, 1) * self._screen_shake * 0.20
            camera.position = (
                self._cam_base_pos[0] + sx,
                self._cam_base_pos[1] + sy,
                self._cam_base_pos[2],
            )
        else:
            self._screen_shake = 0
            camera.position = self._cam_base_pos

        # subtle speed-based FOV
        target_fov = 74 + (self.speed - START_SPEED) * 0.65
        camera.fov  = lerp(camera.fov, target_fov, time.dt * 2.5)

    def handle_input(self, key: str) -> None:
        if key == "escape":
            self.pause_toggle()
            return

        if self.state == "start" and key in ("space", "enter"):
            self.start_game()
            return

        if self.state == "game_over" and key == "r":
            self.restart_game()
            return

        if self.state == "paused":
            if key == "r":
                self.restart_game()
            return

        if self.state != "playing":
            return

        if key in ("a", "left arrow"):
            self.player.move_lane(-1)
        elif key in ("d", "right arrow"):
            self.player.move_lane(1)
        elif key == "space":
            self.player.jump()
        elif key in ("s", "down arrow"):
            self.player.slide()


# ─── entry point ─────────────────────────────────────────────────────────────
app  = Ursina(vsync=True)
game = GameManager()


def update() -> None:
    game.update()


def input(key: str) -> None:
    game.handle_input(key)


import atexit
atexit.register(ProceduralAudio.cleanup)

if __name__ == "__main__":
    app.run()
