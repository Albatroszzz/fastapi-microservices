# FastAPI Microservices 

Два микросервиса на FastAPI с хранением данных в SQLite и упаковкой в Docker с использованием именованных томов.

## Структура проекта

- `todo_app/` — микросервис списка задач (`/items`)
- `shorturl_app/` — микросервис сокращения ссылок (`/shorten`, `/{short_id}`, `/stats/{short_id}`)

## Запуск готовых образов с Docker Hub

```bash
docker volume create todo_data
docker volume create shorturl_data