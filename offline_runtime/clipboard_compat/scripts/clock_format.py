"""Native HWClock4 date/time display properties shared by both Haiwell routes."""


def clock_format(fmt):
    if fmt not in ("YYYY-MM-DD HH:mm:ss", "YYYY/MM/DD HH:mm", "HH:mm:ss"):
        raise ValueError("不支持的海为系统时钟格式。")
    seconds = fmt.endswith("ss")
    date = fmt.startswith("YYYY")
    separator = "-" if "-" in fmt else "/"
    preview = ("2000" + separator + "01" + separator + "01 " if date else "") + ("00:00:00" if seconds else "00:00")
    return {"DateEnable":str(date).lower(),"WeekEnable":"false","TimeEnable":"true","TimeType":"1" if seconds else "0",
            "TimeIsHalf":"false","TimeSign":":","DataType":"7","DataSign":separator,"HWBackOpacity":"100"}, preview
