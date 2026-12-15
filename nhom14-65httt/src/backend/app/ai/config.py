"""Configuration and weights for Vi Viet AI Recommendation engine."""

# Phiên bản thuật toán
ALGORITHM_VERSION_CONTENT = "content_v1"
ALGORITHM_VERSION_EXPLORE = "explore_v1"

# Trọng số xếp hạng cho độ tương đồng, khoảng cách và phản hồi theo đề cương.
WEIGHT_SIMILARITY = 0.70
WEIGHT_DISTANCE = 0.20
WEIGHT_FEEDBACK = 0.10

# Giới hạn hiển thị
DEFAULT_TOP_K = 5
MAX_TOP_K = 5
DEFAULT_RADIUS_KM = 5.0

# Thang đo chung cho độ cay của món và khẩu vị người dùng
MAX_SPICE_LEVEL = 3.0
