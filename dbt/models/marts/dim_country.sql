select
    country_code,
    country_name,
    currency,
    region
from {{ ref('countries') }}
