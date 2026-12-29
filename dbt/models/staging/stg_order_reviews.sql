-- Grain: one row per review and order. One review can cover several orders.
select
    review_id,
    order_id,
    review_score,
    review_comment_title as comment_title,
    review_comment_message as comment,
    review_creation_date::date as sent_date,
    review_answer_timestamp as answered_at
from {{ source('raw', 'order_reviews') }}
