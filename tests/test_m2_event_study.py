"""M2 事件研究纯函数测试：行业词典匹配 + 事件日对齐。"""

from datetime import date, datetime

from scripts.m2_event_study import align_t0, match_boards


class TestMatchBoards:
    def test_semiconductor_keywords(self):
        assert "半导体" in match_boards("SK海力士接到上游涨价申请 存储超级周期")

    def test_lithium_maps_to_energy_metal(self):
        assert "能源金属" in match_boards("碳酸锂价格较昨日上涨2250元/吨")

    def test_geopolitics_no_match(self):
        assert match_boards("俄称一夜击落400余架飞往莫斯科无人机") == []

    def test_central_bank_not_bank_board(self):
        # "央行/人民银行"不应误映射到银行板块
        assert "银行" not in match_boards("央行公开市场将有19358亿元逆回购到期")

    def test_bank_ipo_matches_bank(self):
        assert "银行" in match_boards("五家银行A股IPO候场")

    def test_dedup_multiple_hits(self):
        boards = match_boards("半导体芯片晶圆产能紧张")
        assert boards.count("半导体") == 1


class TestAlignT0:
    TRADING = [date(2026, 7, 2), date(2026, 7, 3), date(2026, 7, 6), date(2026, 7, 7)]

    def test_before_close_same_day(self):
        assert align_t0(datetime(2026, 7, 3, 11, 0), self.TRADING) == date(2026, 7, 3)

    def test_after_close_next_trading_day(self):
        assert align_t0(datetime(2026, 7, 3, 18, 0), self.TRADING) == date(2026, 7, 6)

    def test_weekend_rolls_to_monday(self):
        assert align_t0(datetime(2026, 7, 4, 10, 0), self.TRADING) == date(2026, 7, 6)

    def test_beyond_calendar_returns_none(self):
        assert align_t0(datetime(2026, 7, 7, 18, 0), self.TRADING) is None
