"""Thành phần tham khảo cho các món mô phỏng ở bộ local Thủy Lợi.

Hai cỡ phần dùng chung công thức. Tên món là khóa để khi thực đơn đổi thứ tự
hoặc xuất hiện món khác, dữ liệu không bị gắn nhầm theo vị trí trong danh sách.
"""

from typing import NamedTuple


class Recipe(NamedTuple):
    region: str
    method: str
    spice_level: int
    ingredients: str

    @property
    def names(self) -> list[str]:
        return self.ingredients.split(", ")


RECIPES = {
    "Chả cá Lăng": Recipe("Bắc", "áp chảo", 0, "cá lăng, nghệ, thì là, hành lá, lạc rang, bún"),
    "Chả cá Lăng đặc biệt": Recipe(
        "Bắc", "áp chảo", 1, "cá lăng, nghệ, thì là, hành lá, lạc rang, bún, mắm tôm, ớt"
    ),
    "Lòng Cá": Recipe("Bắc", "xào", 1, "lòng cá, thì là, hành lá, gừng, ớt"),
    "Cơm trắng": Recipe("Phổ biến", "nấu", 0, "gạo, nước"),
    "Sườn xào chua ngọt": Recipe("Bắc", "xào", 0, "sườn heo, cà chua, tỏi, nước mắm, đường, giấm"),
    "Rau xanh xào": Recipe("Phổ biến", "xào", 0, "rau cải, tỏi, dầu ăn, muối"),
    "Nem rán": Recipe("Bắc", "chiên", 0, "bánh đa nem, thịt lợn, trứng gà, miến, mộc nhĩ, cà rốt"),
    "Thịt kho tàu": Recipe("Nam", "kho", 0, "thịt ba chỉ, trứng, nước dừa, nước mắm, đường"),
    "Bánh bao miến thịt hấp": Recipe("Bắc", "hấp", 0, "bột mì, thịt lợn, miến, mộc nhĩ, trứng cút"),
    "Quẩy nóng giòn - 4 cái": Recipe("Bắc", "chiên", 0, "bột mì, nước, men nở, dầu ăn"),
    "Khoai tây lắc phô mai": Recipe("Phổ biến", "chiên", 0, "khoai tây, dầu ăn, phô mai"),
    "Bánh bao đỗ xanh hấp": Recipe("Phổ biến", "hấp", 0, "bột mì, đỗ xanh, đường, men nở"),
    "Bánh gối miến thịt": Recipe("Bắc", "chiên", 0, "bột mì, thịt lợn, miến, mộc nhĩ, trứng cút"),
    "Nem chua rán - 5 cái": Recipe("Bắc", "chiên", 0, "thịt lợn, bì, bột chiên xù, dầu ăn"),
    "Nem chua rán - 10 cái": Recipe("Bắc", "chiên", 0, "thịt lợn, bì, bột chiên xù, dầu ăn"),
    "Viên rau củ hải sản - 10 viên": Recipe(
        "Phổ biến", "chiên", 0, "cá, tôm, cà rốt, ngô, bột năng"
    ),
    "Mực xoắn - 3 viên": Recipe("Phổ biến", "chiên", 0, "mực, cá, bột năng, dầu ăn"),
    "Bò viên - 10 viên": Recipe("Nam", "chiên", 0, "thịt bò, bột năng, tỏi, hạt tiêu"),
    "Cơm tấm - sườn cốt lết": Recipe(
        "Nam", "nướng", 0, "cơm tấm, sườn heo, sả, nước mắm, dưa chuột"
    ),
    "Bún chả truyền thống": Recipe(
        "Bắc", "nướng", 0, "bún, thịt ba chỉ, thịt lợn, nước mắm, đu đủ, rau thơm"
    ),
    "Bún chả viên": Recipe("Bắc", "nướng", 0, "bún, thịt lợn, nước mắm, cà rốt, rau thơm"),
    "Cơm thịt kho tàu - trứng cút": Recipe(
        "Nam", "kho", 0, "cơm, thịt ba chỉ, nước dừa, trứng cút, nước mắm"
    ),
    "Bún chả đặc biệt": Recipe(
        "Bắc", "nướng", 0, "bún, thịt ba chỉ, thịt lợn, nem rán, nước mắm, rau thơm"
    ),
    "Bún Chả": Recipe("Bắc", "nướng", 0, "bún, thịt lợn, nước mắm, đu đủ, rau thơm"),
    "Xúc xích rán": Recipe("Phổ biến", "chiên", 0, "xúc xích, thịt lợn, dầu ăn"),
    "Nước ép dứa": Recipe("Phổ biến", "ép", 0, "dứa, đá"),
    "Nước ép cam dứa": Recipe("Phổ biến", "ép", 0, "cam, dứa, đá"),
    "Cơm gà sốt chua ngọt": Recipe(
        "Phổ biến", "chiên", 0, "cơm, thịt gà, cà chua, dứa, tỏi, đường"
    ),
    "Cơm gà sốt nấm": Recipe("Phổ biến", "áp chảo", 0, "cơm, thịt gà, nấm hương, hành tây, bơ"),
    "Bún riêu cua bò": Recipe("Bắc", "nấu", 1, "bún, cua, thịt bò, đậu phụ, cà chua, mắm tôm, ớt"),
    "Cơm rang dưa bò": Recipe("Bắc", "rang", 0, "cơm, dưa chua, thịt bò, trứng gà, tỏi"),
    "Cơm rang tôm XO": Recipe("Phổ biến", "rang", 1, "cơm, tôm, trứng gà, sốt xo, hành lá, ớt"),
    "Cơm sườn non sốt chua ngọt": Recipe(
        "Phổ biến", "xào", 0, "cơm, sườn heo, cà chua, đường, giấm"
    ),
    "Cơm ba chỉ chao móc mật": Recipe(
        "Bắc", "chiên", 0, "cơm, thịt ba chỉ, lá mắc mật, tỏi, nước mắm"
    ),
    "Cơm gà karaage độc quyền": Recipe(
        "Nhật Bản", "chiên", 0, "cơm, thịt gà, bột mì, xì dầu, gừng"
    ),
    "Cơm cá ngừ kho thịt ba chỉ nước dừa xiêm": Recipe(
        "Nam", "kho", 0, "cơm, cá ngừ, thịt ba chỉ, nước dừa, nước mắm"
    ),
    "Bánh tráng phơi sương xé muối sate": Recipe(
        "Nam", "trộn", 2, "bánh tráng, muối tôm, sa tế, ớt, quất"
    ),
    "Bánh Tráng Nướng Truyền Thống": Recipe(
        "Trung", "nướng", 1, "bánh tráng, trứng gà, hành lá, tôm khô, tương ớt"
    ),
    "Bánh Tráng Nướng Phomai Đặc Biệt": Recipe(
        "Trung", "nướng", 1, "bánh tráng, trứng gà, phô mai, tôm khô, hành lá, tương ớt"
    ),
    "Bánh Tráng Trộn Sài Gòn": Recipe(
        "Nam", "trộn", 2, "bánh tráng, trứng cút, bò khô, xoài xanh, rau răm, lạc rang, sa tế"
    ),
    "Bánh gà phô mai": Recipe(
        "Phổ biến", "chiên", 0, "thịt gà, phô mai, bột mì, trứng gà, bột chiên xù"
    ),
    "Nem chua rán đặc biệt": Recipe("Bắc", "chiên", 0, "thịt lợn, bì, trứng gà, bột chiên xù"),
    "Bánh gối": Recipe("Bắc", "chiên", 0, "bột mì, thịt lợn, trứng cút, mộc nhĩ, cà rốt"),
    "Bánh tôm": Recipe("Bắc", "chiên", 0, "tôm, khoai lang, bột mì, bột gạo, dầu ăn"),
    "Há cảo chiên": Recipe("Phổ biến", "chiên", 0, "tôm, thịt lợn, bột năng, dầu ăn"),
    "Lẩu ếch măng cay": Recipe("Bắc", "nấu", 3, "thịt ếch, măng, ớt, sa tế, rau muống, nước dùng"),
    "Lẩu Thái chua cay": Recipe("Thái Lan", "nấu", 3, "tôm, mực, sả, nước cốt dừa, nấm, chanh, ớt"),
    "Lẩu cá lăng": Recipe("Bắc", "nấu", 1, "cá lăng, măng, cà chua, thì là, ớt, nước dùng"),
    "Cơm niêu gà sốt nấm": Recipe("Phổ biến", "nấu", 0, "cơm, thịt gà, nấm hương, hành tây"),
    "Cơm niêu bò sốt tiêu đen": Recipe(
        "Phổ biến", "xào", 1, "cơm, thịt bò, hạt tiêu, hành tây, xì dầu"
    ),
    "Cơm niêu cá kho thịt ba chỉ": Recipe("Bắc", "kho", 0, "cơm, cá, thịt ba chỉ, nước mắm, riềng"),
    "Cơm niêu cá thu sốt cà": Recipe(
        "Phổ biến", "nấu", 0, "cơm, cá thu, cà chua, hành lá, nước mắm"
    ),
    "Cơm gà (Oyako Don)": Recipe("Nhật Bản", "nấu", 0, "cơm, thịt gà, trứng gà, hành tây, xì dầu"),
    "Cơm Colet Heo (Tonkatsu Don)": Recipe(
        "Nhật Bản", "chiên", 0, "cơm, thịt lợn, bột mì, trứng gà, bột chiên xù"
    ),
    "Canh Miso Rong Biển": Recipe(
        "Nhật Bản", "nấu", 0, "rong biển, đậu phụ, tương miso, nước dùng"
    ),
    "Gà Rán Sốt Kem Nấm Truffle": Recipe(
        "Hàn Quốc", "chiên", 0, "thịt gà, bột mì, nấm, kem sữa, bơ"
    ),
    "Ghimbap Khổng Lồ Size XL": Recipe(
        "Hàn Quốc", "cuốn", 0, "cơm, rong biển, trứng gà, cà rốt, dưa chuột, dầu mè"
    ),
    "Tokbokki Rose": Recipe("Hàn Quốc", "nấu", 2, "bánh gạo, chả cá, sữa, phô mai, tương ớt"),
}
