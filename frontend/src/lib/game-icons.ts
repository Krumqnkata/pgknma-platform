import {
  Award, BookOpen, Bot, Brain, Cake, Calculator, CalendarCheck, Camera, Clock, CodeXml, Compass, Cpu, Crown, Flag, Flame, Gamepad2, Gem, Gift, Globe,
  GraduationCap, Handshake, Headphones, Heart, Image, Laptop, Leaf, Lightbulb, Medal, Megaphone, MessageCircle, Mic, Music, Palette, PartyPopper, Pencil,
  Puzzle, Rocket, ShieldCheck, Smile, Snowflake, Sparkles, Sprout, Star, Sun, Target, ThumbsUp, TreePine, Trophy, Users, Vote, Zap, type LucideIcon,
} from "lucide-react";

/** The pictures that a badge, a level and a reward can have. The admin offers the same ones (backend/blog/game_icons.json, scripts/game-icon.mjs). */
export const GAME_ICONS: Record<string, LucideIcon> = {
  award: Award, trophy: Trophy, medal: Medal, crown: Crown, star: Star, sparkles: Sparkles, gem: Gem, flame: Flame, zap: Zap, rocket: Rocket,
  target: Target, flag: Flag, "shield-check": ShieldCheck, heart: Heart, "thumbs-up": ThumbsUp, smile: Smile, "party-popper": PartyPopper, gift: Gift,
  cake: Cake, "book-open": BookOpen, "graduation-cap": GraduationCap, pencil: Pencil, brain: Brain, lightbulb: Lightbulb, calculator: Calculator,
  "code-xml": CodeXml, cpu: Cpu, laptop: Laptop, bot: Bot, "gamepad-2": Gamepad2, puzzle: Puzzle, music: Music, headphones: Headphones, mic: Mic,
  camera: Camera, image: Image, palette: Palette, megaphone: Megaphone, "message-circle": MessageCircle, users: Users, handshake: Handshake, vote: Vote,
  "calendar-check": CalendarCheck, clock: Clock, sprout: Sprout, leaf: Leaf, "tree-pine": TreePine, snowflake: Snowflake, sun: Sun, globe: Globe, compass: Compass,
};

export const gameIcon = (name: unknown, otherwise: LucideIcon) => (typeof name === "string" && GAME_ICONS[name]) || otherwise;
