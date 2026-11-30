"""Configuration and weights for Vi Viet AI Recommendation engine."""

# Phien ban thuat toan
ALGORITHM_VERSION_CONTENT = "content_v1"
ALGORITHM_VERSION_EXPLORE = "explore_v1"

# Trong so xep hang theo de cuong:
# Score = 0.70 * similarity + 0.20 * distance + 0.10 * feedback
WEIGHT_SIMILARITY = 0.70
WEIGHT_DISTANCE = 0.20
WEIGHT_FEEDBACK = 0.10

# Gioi han hien thi
DEFAULT_TOP_K = 5
MAX_TOP_K = 10
DEFAULT_RADIUS_KM = 5.0

# Trong so dac trung khi tinh tuong dong cosine giua ho so khau vi va mon an
WEIGHT_FEATURE_REGION = 0.35
WEIGHT_FEATURE_SPICE = 0.25
WEIGHT_FEATURE_INGREDIENTS = 0.40

# Thang do chuan hoa
MAX_SPICE_LEVEL = 3.0
