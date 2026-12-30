-- Grain: one row per review and order, as in staging. Holds no review text.
select
    reviews.review_id,
    reviews.order_id,
    reviews.review_score,
    reviews.answered_at,
    -- Empty when the review was not classified: more than 3 stars, or no words.
    labels.topic
from {{ ref('stg_order_reviews') }} as reviews
left join {{ ref('review_labels') }} as labels on reviews.review_id = labels.review_id
