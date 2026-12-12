
-- Начальный справочник продуктов
WITH initial_products (product_name, calories_per_100g) AS (
    VALUES
        ('Яблоко', 52),
        ('Банан', 89),
        ('Апельсин', 47),
        ('Огурец', 15),
        ('Помидор', 18),
        ('Морковь', 41),
        ('Картофель сырой', 77),
        ('Рис сухой', 350),
        ('Гречка сухая', 343),
        ('Овсяные хлопья', 370),
        ('Куриная грудка сырая', 120),
        ('Яйцо куриное', 157),
        ('Молоко 2,5%', 52),
        ('Творог 5%', 121),
        ('Хлеб пшеничный', 265),
        ('Масло сливочное 82,5%', 748),
        ('Масло подсолнечное', 899),
        ('Сахар', 400),
        ('Вода', 0)
)
INSERT INTO products (
    user_id,
    product_name,
    calories_per_100g
)
SELECT
    NULL,
    p.product_name,
    p.calories_per_100g
FROM initial_products AS p
WHERE NOT EXISTS (
    SELECT 1
    FROM products AS existing
    WHERE existing.user_id IS NULL
        AND existing.product_name = p.product_name
);
