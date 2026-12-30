-- Phase 32-35 MesenCE reference capture template.
-- Supports controller-input-only scenarios and explicitly classified direct-state-injection scenarios.
local OUT = "C:/Leonov/ROM-Inspector-git/output/semantic-model-v2/phase-32-35/evidence/emulator/controlled_chain_room0x13/"
local MAX_FRAMES = 1319
local SAMPLE_STRIDE = 1
local frame = 1
local mt = emu.memType
local ct = emu.cpuType
local rb = function(a) return emu.read(a, mt.nesInternalRam) end
local WINDOWS = {{620,623,{"start"}},{820,823,{"start"}}}
local INJECT = {[20]={{1853,1},{156,174},{157,1},{163,172},{160,172},{165,17},{169,0},{242,0},{175,0},{171,0},{172,1}},[21]={{165,0},{169,0},{242,0},{175,0}},[38]={{156,64},{157,0},{163,196},{160,196},{165,0},{175,0},{171,0},{172,0}},[39]={{165,0},{169,0},{242,0},{175,0}},[56]={{156,64},{157,0},{163,196},{160,196},{165,0},{175,0},{171,0},{172,0}},[57]={{165,0},{169,0},{242,0},{175,0}}}
local FIELD_ADDRS = {10,11,12,13,17,21,72,75,78,79,91,136,137,142,145,146,147,148,149,150,151,152,154,156,157,158,159,160,161,162,163,164,165,166,169,170,171,172,173,174,175,176,177,180,181,182,183,184,185,191,192,193,197,198,207,208,209,210,239,240,241,242,243,244,245,248,249,250,251,252,254,768,770,771,772,773,774,775,776,777,778,779,780,781,782,783,784,785,786,787,788,789,790,791,792,793,794,795,796,797,798,799,800,801,802,803,804,805,806,807,808,809,810,811,812,813,814,815,816,817,818,819,820,821,822,823,824,825,826,827,828,829,830,831,832,833,834,835,836,837,838,839,840,841,842,843,844,845,846,847,848,849,850,851,852,853,854,856,857,858,860,861,862,864,865,866,869,870,871,873,874,875,877,878,879,881,882,883,885,886,887,889,890,891,893,894,895,897,898,899,900,901,902,903,904,905,906,907,908,909,910,911,912,913,914,915,916,917,918,919,920,921,922,923,924,925,926,927,928,929,930,931,932,935,936,939,940,943,944,947,948,955,956,959,960,961,963,965,966,967,968,969,971,972,974,975,976,977,978,979,981,983,985,1253,1254,1255,1256,1257,1258,1259,1260,1261,1262,1263,1264,1265,1266,1267,1268,1269,1270,1271,1272,1273,1274,1275,1276,1277,1278,1279,1280,1281,1282,1283,1284,1285,1286,1287,1288,1289,1290,1291,1292,1293,1294,1295,1296,1297,1298,1299,1300,1301,1302,1303,1304,1305,1306,1307,1308,1309,1310,1311,1312,1313,1314,1315,1316,1317,1318,1319,1320,1321,1322,1323,1324,1325,1326,1409,1410,1411,1412,1413,1414,1415,1416,1417,1418,1419,1424,1426,1427,1428,1429,1430,1431,1432,1433,1434,1435,1436,1437,1438,1439,1440,1441,1442,1443,1444,1445,1446,1447,1448,1449,1450,1451,1452,1453,1454,1455,1456,1457,1458,1459,1460,1461,1462,1463,1464,1465,1466,1467,1468,1469,1470,1471,1472,1473,1474,1475,1476,1477,1478,1479,1480,1481,1482,1483,1484,1485,1486,1487,1488,1489,1490,1491,1492,1493,1494,1495,1496,1497,1498,1499,1500,1501,1502,1503,1504,1505,1506,1507,1508,1509,1510,1511,1512,1513,1514,1515,1516,1517,1518,1519,1520,1521,1522,1523,1524,1525,1526,1527,1528,1529,1530,1531,1532,1533,1534,1535,1536,1537,1538,1539,1540,1541,1542,1543,1544,1545,1546,1547,1548,1549,1550,1551,1552,1553,1554,1555,1556,1557,1558,1559,1560,1561,1562,1563,1564,1565,1566,1567,1568,1569,1570,1571,1572,1573,1574,1575,1576,1577,1578,1579,1580,1581,1582,1583,1584,1585,1586,1587,1588,1589,1590,1591,1592,1593,1594,1595,1596,1597,1598,1599,1600,1601,1602,1603,1604,1605,1606,1607,1608,1609,1610,1611,1612,1613,1614,1615,1616,1617,1618,1619,1620,1621,1622,1623,1624,1625,1626,1627,1628,1629,1630,1631,1632,1633,1634,1635,1636,1637,1638,1639,1640,1641,1642,1643,1644,1645,1646,1647,1648,1649,1650,1651,1652,1653,1654,1655,1656,1657,1658,1659,1660,1661,1662,1663,1664,1665,1666,1667,1668,1669,1670,1671,1672,1673,1674,1675,1676,1677,1678,1679,1680,1681,1682,1683,1684,1685,1686,1687,1688,1689,1690,1691,1692,1693,1694,1695,1696,1697,1698,1699,1700,1701,1702,1703,1704,1705,1706,1707,1708,1709,1710,1711,1712,1713,1714,1715,1716,1717,1718,1719,1720,1721,1722,1723,1724,1725,1726,1727,1728,1729,1730,1731,1732,1733,1734,1735,1736,1737,1738,1739,1740,1741,1742,1743,1744,1745,1746,1747,1748,1749,1750,1751,1752,1753,1754,1755,1756,1757,1758,1759,1760,1761,1762,1763,1764,1765,1766,1767,1768,1769,1770,1771,1772,1773,1774,1775,1776,1777,1778,1779,1780,1781,1782,1783,1784,1785,1786,1787,1788,1789,1790,1791,1792,1793,1794,1795,1796,1797,1798,1799,1800,1801,1802,1803,1804,1810,1811,1812,1813,1814,1815,1816,1817,1825,1826,1827,1828,1829,1830,1831,1832,1833,1834,1835,1836,1837,1838,1839,1840,1841,1842,1843,1844,1845,1846,1847,1848,1849,1850,1851,1852,1853,1854,1855,1856,1857,1858,1859,1860,1861,1862,1863,1864,1865,1866,1867,1868,1869,1870,1871,1872,1873,1874,1875,1876,1877,1878,1879,1880,1881,1882,1883,1884,1885,1886,1887,1888,1889,1890,1891,1892,1893,1894,1895,1896,1897,1898,1899,1900,1901,1902,1903,1904,1907,1908,1909,1910,1911,1912,1913,1914,1915,1916,1917,1918,1919,1920,1921,1922,1923,1924,1925,1926,1927,1928,1929,1930,1931,1932,1933,1934,1935,1936,1937,1938,1939}
local EVENT_ADDRS = {"F50A","F9F5","CFF9","D7DD","D7BF","D8D8","D931","D63F","D522","DA5A","DA92","D0C8","F328","9754","976C","96E5","F3BD","A845","BBC8","949C","AA0B","E190"}
local function buttonsFor(n)
  local t = { a=false,b=false,start=false,select=false,up=false,down=false,left=false,right=false }
  for _,w in ipairs(WINDOWS) do
    if n >= w[1] and n <= w[2] then for _,nm in ipairs(w[3]) do t[nm] = true end end
  end
  return t
end
emu.addEventCallback(function()
  local tick = frame - 899
  if INJECT[tick] then
    for _,p in ipairs(INJECT[tick]) do
      if p[1] == "u16" then
        emu.write(p[2], p[3] % 256, mt.nesInternalRam)
        emu.write(p[2] + 1, math.floor(p[3] / 256) % 256, mt.nesInternalRam)
      else
        emu.write(p[1], p[2], mt.nesInternalRam)
      end
    end
  end
  emu.setInput(buttonsFor(frame), 0)
end, emu.eventType.inputPolled)
local f = io.open(OUT.."states.ndjson","w")
local fe = io.open(OUT.."events.ndjson","w")
local function ev(kind, addr)
  local tick = frame - 899
  if tick < 0 then return end
  local c = emu.getCpuState()
  fe:write(string.format('{"tick":%d,"frame":%d,"pc":%d,"kind":"%s","addr":"%04X","room":%d,"wx":%d,"sy":%d,"a5":%d}\n',
    tick, frame, c.pc or 0, kind, addr, rb(0x93), rb(0x9C) | (rb(0x9D) << 8), rb(0xA3), rb(0xA5)))
end
for _,a in ipairs(EVENT_ADDRS) do
  local addr = tonumber(a, 16)
  emu.addMemoryCallback(function(_a, _v) ev(a, addr) end, emu.callbackType.exec, addr, addr, ct.nes, mt.nesMemory)
end
local CHECKPOINT_FRAMES = {954,955,956,969,989,1019,1079,1159,1259,1319}
local CHECKPOINT_SET = {}
for _,cf in ipairs(CHECKPOINT_FRAMES) do CHECKPOINT_SET[cf] = true end
local function writeHex(name, getter, n)
  local fh = io.open(OUT.."/"..name, "w"); local t = {}
  for i=0,n-1 do t[#t+1] = string.format("%02X", getter(i) & 0xFF) end
  fh:write(table.concat(t)); fh:close()
end
local function writeBin(name, getter, n)
  local fh = io.open(OUT.."/"..name, "wb"); local buf = {}
  for i=0,n-1 do
    buf[#buf+1] = string.char(getter(i) & 0xFF)
    if #buf >= 256 then fh:write(table.concat(buf)); buf = {} end
  end
  if #buf > 0 then fh:write(table.concat(buf)) end
  fh:close()
end
local function snap(n)
  local p = string.format("%05d", n)
  local ok, png = pcall(emu.takeScreenshot)
  if ok and png then
    local fs = io.open(OUT.."/shot_"..p..".png", "wb")
    if fs then fs:write(png); fs:close() end
  end
  writeHex("oam_"..p..".hex", function(i) return rb(0x0200+i) end, 256)
  writeHex("pal_"..p..".hex", function(i) return emu.read(i, mt.nesPaletteRam) end, 32)
  writeHex("ntphys_"..p..".hex", function(i) return emu.read(i, mt.nesNametableRam) end, 2048)
  writeHex("ntppu_"..p..".hex", function(i) return emu.read(0x2000+i, mt.nesPpuDebug) end, 4096)
  writeBin("ram_"..p..".bin", function(i) return rb(i) end, 2048)
  writeBin("chr_"..p..".bin", function(i) return emu.read(i, mt.nesChrRam) end, 8192)
end
emu.addEventCallback(function()
  local tick = frame - 899
  if tick >= 0 and (tick % SAMPLE_STRIDE == 0 or CHECKPOINT_SET[frame] or tick == 0) then
    local parts = {}
    for _,a in ipairs(FIELD_ADDRS) do parts[#parts+1] = string.format('"%04X":%d', a, rb(a)) end
    f:write(string.format('{"tick":%d,"frame":%d,%s}\n', tick, frame, table.concat(parts, ",")))
  end
  if CHECKPOINT_SET[frame] then snap(frame) end
  if frame >= MAX_FRAMES then f:close(); fe:close(); emu.stop() end
  frame = frame + 1
end, emu.eventType.endFrame)
