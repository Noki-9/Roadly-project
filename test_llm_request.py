#!/usr/bin/env python
"""Реальный тест LLM: отправляет roadmap-запрос через код приложения.

Использование:
    .venv/bin/python test_llm_request.py
    .venv/bin/python test_llm_request.py --model google/gemma-4-31b-it:free
    .venv/bin/python test_llm_request.py \
        --prompt "Хочу выучить Python за 3 месяца" \
        --level новичок --pace спокойный --horizon "3 месяца"

Скрипт вызывает тот же llm.llm_calls.call_llm, что и сайт: проверяются системный
промпт, JSON-схема, парсинг ответа и валидация Pydantic. Ключ не печатается.
Код выхода: 0 — roadmap получен, 1 — ошибка.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

# Позволяет запускать скрипт из любого каталога.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx
from fastapi import HTTPException

import llm.llm_calls as calls
from core.env_config import LLM_MODEL, LLM_TIMEOUT
from core.pydantic_models import LEVELS, PACES, RoadmapRequest

HORIZONS = ("1 месяц", "3 месяца", "6 месяцев", "1 год")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Проверка LLM реальным запросом на генерацию roadmap."
    )
    parser.add_argument(
        "--model",
        default=LLM_MODEL,
        help=f"ID модели (по умолчанию из .env: {LLM_MODEL})",
    )
    parser.add_argument(
        "--prompt",
        default="Хочу выучить Python и собрать первый pet-проект за три месяца",
        help="Цель пользователя",
    )
    parser.add_argument("--level", default="новичок", choices=sorted(LEVELS))
    parser.add_argument("--pace", default="спокойный", choices=sorted(PACES))
    parser.add_argument("--horizon", default="3 месяца", choices=HORIZONS)
    parser.add_argument(
        "--timeout",
        type=float,
        default=max(LLM_TIMEOUT, 180.0),
        help="Таймаут запроса в секундах",
    )
    return parser.parse_args()


async def run(args: argparse.Namespace) -> int:
    # call_llm читает модель из модульной переменной.
    calls.LLM_MODEL = args.model

    request = RoadmapRequest(
        prompt=args.prompt,
        level=args.level,
        pace=args.pace,
        horizon=args.horizon,
    )

    print(f"Модель:   {args.model}")
    print(f"Запрос:   {request.prompt}")
    print(f"Уровень:  {request.level} | темп: {request.pace} | горизонт: {request.horizon}")
    print("Отправляю запрос...\n")

    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(args.timeout, connect=20.0)
        ) as http:
            roadmap = await calls.call_llm(request, http)
    except HTTPException as exc:
        elapsed = time.perf_counter() - started
        print(f"✗ Ошибка за {elapsed:.1f} c (HTTP {exc.status_code}): {exc.detail}")
        return 1
    except Exception as exc:  # noqa: BLE001 — сеть, таймаут, парсинг
        elapsed = time.perf_counter() - started
        print(f"✗ Ошибка за {elapsed:.1f} c: {type(exc).__name__}: {exc}")
        return 1

    elapsed = time.perf_counter() - started
    tasks = sum(len(phase.tasks) for phase in roadmap.phases)

    print(f"✓ Roadmap получен за {elapsed:.1f} c")
    print(f"  title:    {roadmap.title}")
    print(f"  duration: {roadmap.duration}")
    print(f"  level:    {roadmap.level}")
    print(f"  phases:   {len(roadmap.phases)}")
    print(f"  tasks:    {tasks}")
    print(f"  skills:   {len(roadmap.skills)}")
    print(f"  resources:{len(roadmap.resources)}")
    print(f"  demo:     {roadmap.demo}")
    if roadmap.summary:
        print(f"\n  {roadmap.summary}")

    first = roadmap.phases[0]
    print(f"\n  Первый этап: {first.title} ({first.duration or 'срок не указан'})")
    for task in first.tasks[:3]:
        print(f"    • {task}")
    return 0


def main() -> None:
    sys.exit(asyncio.run(run(parse_args())))


if __name__ == "__main__":
    main()
