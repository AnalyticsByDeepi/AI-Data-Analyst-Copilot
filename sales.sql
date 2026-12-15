USE sales_copilot;

-- 1. Check total revenue
SELECT 
    ROUND(SUM(price), 2) AS total_product_sales
FROM order_items;


-- 2. Top 10 product categories by sales
SELECT
    COALESCE(ct.product_category_name_english,
             p.product_category_name,
             'Unknown') AS category,
    ROUND(SUM(oi.price), 2) AS revenue
FROM order_items oi
JOIN products p
    ON oi.product_id = p.product_id
LEFT JOIN category_translation ct
    ON p.product_category_name = ct.product_category_name
GROUP BY category
ORDER BY revenue DESC
LIMIT 10;


-- 3. Monthly sales
SELECT
    DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS month,
    ROUND(SUM(oi.price), 2) AS revenue
FROM orders o
JOIN order_items oi
    ON o.order_id = oi.order_id
GROUP BY month
ORDER BY month;


-- 4. Payment method usage
SELECT
    payment_type,
    COUNT(*) AS payment_count,
    ROUND(SUM(payment_value), 2) AS payment_value
FROM payments
GROUP BY payment_type
ORDER BY payment_count DESC;


-- 5. Average review score
SELECT
    ROUND(AVG(review_score), 2) AS average_review_score
FROM reviews;