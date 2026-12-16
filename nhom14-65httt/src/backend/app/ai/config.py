"""Configuration and weights for Vi Viet AI Recommendation engine."""

# Phiên bản thuật toán
ALGORITHM_VERSION_CONTENT = "content_v2"
ALGORITHM_VERSION_EXPLORE = "explore_v1"

# Trọng số xếp hạng cho độ tương đồng, khoảng cách và phản hồi theo đề cương.
WEIGHT_SIMILARITY = 0.70
WEIGHT_DISTANCE = 0.20
WEIGHT_FEEDBACK = 0.10

# Trọng số tương đối của từng nhóm đặc trưng khi so sánh nội dung.
# Nhóm không có tín hiệu từ hồ sơ sẽ được bỏ trước khi chuẩn hóa.
CONTENT_WEIGHTS = (0.35, 0.25, 0.40)  # vùng miền, độ cay, nguyên liệu
METHOD_WEIGHT = 0.15
EXPLORATION_MARGIN = 0.10

# Giới hạn hiển thị
DEFAULT_TOP_K = 5
MAX_TOP_K = 5
DEFAULT_RADIUS_KM = 5.0

# Thang đo chung cho độ cay của món và khẩu vị người dùng
MAX_SPICE_LEVEL = 3.0
