-- Пользователи
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    login TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    -- Профиль можно заполнить после регистрации.
    sex TEXT,
    age INTEGER CHECK (age > 0),
    height_cm REAL CHECK (height_cm > 0),
    activity_level TEXT,
    target_weight REAL CHECK (target_weight > 0)
);

-- Справочник продуктов
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    -- NULL обозначает общий продукт, иначе продукт принадлежит пользователю.
    user_id INTEGER,
    product_name TEXT NOT NULL,
    calories_per_100g REAL NOT NULL
        CHECK (calories_per_100g >= 0),

    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Дни дневника питания
CREATE TABLE IF NOT EXISTS diary_days (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    -- Дата хранится в формате ГГГГ-ММ-ДД.
    diary_date TEXT NOT NULL,
    -- 0 — день не завершён, 1 — завершён.
    is_completed INTEGER NOT NULL DEFAULT 0
        CHECK (is_completed IN (0, 1)),

    FOREIGN KEY (user_id) REFERENCES users(id),
    -- Один день дневника на пользователя и дату.
    UNIQUE (user_id, diary_date)
);

-- Записи дневника питания
CREATE TABLE IF NOT EXISTS food_records (
    id INTEGER PRIMARY KEY,
    day_id INTEGER NOT NULL,
    -- Ссылка на продукт может исчезнуть при его удалении.
    product_id INTEGER,
    -- Название и калорийность сохраняются в дневнике на момент добавления.
    product_name TEXT NOT NULL,
    calories_per_100g REAL NOT NULL
        CHECK (calories_per_100g >= 0),
    weight_g REAL NOT NULL CHECK (weight_g > 0),
    meal_type TEXT NOT NULL,

    -- Удаление дня удаляет связанные записи питания.
    FOREIGN KEY (day_id) REFERENCES diary_days(id)
        ON DELETE CASCADE,

    -- Удаление продукта не удаляет историю питания.
    FOREIGN KEY (product_id) REFERENCES products(id)
        ON DELETE SET NULL
);

-- Результаты взвешиваний
CREATE TABLE IF NOT EXISTS weight_records (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    record_date TEXT NOT NULL,
    weight_kg REAL NOT NULL CHECK (weight_kg > 0),

    FOREIGN KEY (user_id) REFERENCES users(id),
    -- Не более одного взвешивания пользователя за дату.
    UNIQUE (user_id, record_date)
);

-- История параметров энергетического баланса
CREATE TABLE IF NOT EXISTS energy_settings (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    -- Дата начала действия параметров для сохранения истории.
    effective_date TEXT NOT NULL,
    tdee REAL CHECK (tdee > 0),
    calorie_target REAL CHECK (calorie_target > 0),

    FOREIGN KEY (user_id) REFERENCES users(id),
    -- Один набор параметров на пользователя и дату начала действия.
    UNIQUE (user_id, effective_date)
);
