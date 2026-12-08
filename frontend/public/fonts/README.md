# Локальні шрифти

Файли `.woff2` для latin і cyrillic підмножин — щоб застосунок не робив
жодних запитів до Google Fonts, малювався одразу й працював офлайн.

| Родина | Ваги | Призначення | Ліцензія |
|---|---|---|---|
| Manrope | 400, 500, 600, 700, 800 | інтерфейс, текст | SIL Open Font License 1.1 |
| Playfair Display | 700 | заголовки, номери пар | SIL Open Font License 1.1 |
| JetBrains Mono | 400, 600 | час, аудиторії, цифри | SIL Open Font License 1.1 |

Джерело: [Google Fonts](https://fonts.google.com). Підмножини й `unicode-range`
описані в `src/styles/fonts.css`; там же підключення через `@font-face`.

Щоб оновити шрифт, завантажте новий `.woff2` у цю теку, замініть файл і
перевірте `unicode-range` у `fonts.css`. Імена файлів — `родина-вага-підмножина.woff2`.
