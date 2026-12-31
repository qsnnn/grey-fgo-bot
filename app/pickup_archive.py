"""Regional historical banner schedules. All values are collection numbers.

Rows follow mstGacha IDs (not artwork IDs or a date-based year offset).
The two offsets refer to CN 5000000+n and JP 50000001+10*n.
Sources: Atlas mstGacha by region, chaldea-data wiki.summons and the
publisher schedules linked there. Never extend a rotation past its last ID.
"""



def paired(base, partners):
    return [(base, p) for p in partners]


# Same sequence only; CN and JP often released events in different orders.
# Refer to CN_RUNS for the notice keys and the full ordered roster.
JP_EQUIVALENTS = {
    580:133, 732:242, 943:452, 952:481, 962:491, 973:461, 984:502,
    1007:524, 1040:557, 1049:566, 1059:576, 1084:600, 1091:607,
    1100:616, 1110:626, 1114:638, 1138:654, 1147:663, 1148:664,
    1155:672, 1187:691, 1194:711, 1201:718, 1212:722, 1219:729,
    1241:750, 1249:757, 1262:776, 1276:769, 1283:794, 1291:802,
    1312:823, 1320:831, 1328:853, 1352:863, 1401:912, 1408:919,
    1409:920, 1415:926, 1434:472, 1460:953, 1576:1085, 1754:1255,
    1777:1273, 1940:1436, 2000:1496, 2178:1686,
}

# A tuple denotes simultaneous SSR pickups, including non-limited partners.
# "selection" covers themed, CE-only or SR-only banners with no specific SSR.
TRIO = (127,76,118)
BABYLON = [(142,143),142,143,(142,143),142,143,(142,143)]
APO = [270,216,85,93,199,59,75]
SUMMER = [99,113,(99,113)] * 2
RUNS = [
    (430,100,[(2,8,85,65,62,59)]),
    (440,101,[(2,76,119)]),
    (600,150,['selection']),
    (None,152,[93]),
    (630,153,[160]+paired(160,[37,52,77,84,85,98,118,143])),
    (620,163,['selection']),
    (650,None,[161,77,(161,77),161]),
    (None,173,[161,77,161,(161,77)]),
    (654,177,[90,12,(90,12),85,62]*2+[(90,12)]),
    (680,190,[142,60,144]+[(142,60),(142,144),(142,60,144),142]*2),
    (691,201,[112]),
    (703,222,[(119,76)]),
    (704,213,[128]*5),
    (709,218,[129]*4),
    # news.fate-go.jp/2017/2nd_pickup/ (two concurrent story chapters)
    (714,224,[173,(173,2),(173,59),(173,8),(173,65),(173,76,77),
              (173,99,98,97),(173,119,118),(173,143,144),(173,156),
              (173,169),(173,127),173]),
    (727,237,[175]*5),
    (736,246,SUMMER),
    (742,252,[136]),
    (760,268,[88,90,(88,90),88,90,88,90,(88,90),88,90,88]),
    (771,279,[68,161,(68,161),68,161,68,161,(68,161),68,161,68]),
    (782,290,[150,2,119,(150,2,119),150,(150,2),(150,119),(150,2,119)]),
    (790,298,[139]*5),
    (795,303,[TRIO,127,118,76]+[TRIO]*4),
    (803,311,[2]*5),
    (808,316,[153]*7),
    (815,323,[(112,114),112,114]+[(112,114)]*3),
    (821,329,[189]*13),
    (834,342,[(118,113),113,118]*2+[(118,113)]),
    (841,349,[93,59,75,52,85,76]*2+[93]),
    (854,363,[142]*9),
    (989,372,['selection']),
    (864,373,['selection']*7),
    (None,382,[(196,8)]),
    (None,398,[(106,127),106,127,(106,127),106]),
    (902,423,[65]*11),
    (925,434,[199]+paired(199,[2,76,8,60,119,97,59])+[199]+
             paired(199,[99,144,65,75,189,113,169,62])),
    (1013,530,[37,(37,113)]),
    # news.fate-go.jp/2018/apocrypha_ca_pu/ and /2018/extella_link/
    (1019,537,[(93,199),(85,93),(85,199),(76,93),(76,199)]+
              [(75,59),(52,59),(75,52)]*3+[59,52,75]*2),
    (1068,585,[8,2,84,85,65,62,59,'selection',8,2,84,85,65,62,59]),
    (1083,None,[2]),
    (1106,622,[(99,169)]),
    (None,689,[108]),
    (1175,699,[189]*12),
    (1195,712,[99,98,(98,99),99,98,(98,99)]),
    (1205,989,BABYLON),
    (None,736,[226]*7),
    (1239,748,[(232,144)]),
    (None,859,[155]*4),
    (None,876,[241]*7),
    (1381,892,[(8,127),127,8,127,8,(8,127)]),
    (1387,898,[(189,235),235,189,(189,235)]),
    (1391,None,[84]),
    (1426,None,[TRIO,127,118,76]+[TRIO]*4),
    (1443,None,[143]),
    (1457,950,[150]*3),
    (1467,960,['selection']),
    (1468,961,[(77,75),77,75]*2+[(77,75)]),
    (1652,1012,[(160,118)]),
    (None,1013,[270,(270,97),270,270,270,(270,97),(270,97),270]),
    (None,1028,[(270,97)]),
    (1515,1021,[(212,201),212,201]*2+[(212,201)]),
    (1688,1071,['selection']*7),
    (1569,1078,[(232,226),232,226]*2+[(232,226)]),
    (1600,1109,paired(277,[84,98,206,85,212,52,37,235,118,143,77,226])),
    (1613,1122,[277]*8),
    (1679,1156,[(189,244),189,244,(189,244),189,189,244,244,(189,244)]),
    (1671,1184,[209,235,250,209,235]),
    (1708,1204,[150]*3),
    (1727,1223,['selection']),
    (1740,1236,['selection']*14),
    (1766,1262,[213]*11),
    (1878,None,[300]),
    (1883,1379,[85,(84,85)]),
    (1922,1418,['selection']*11),
    (1967,1463,paired(93,[278,212,52,296,85,77,206,235])+[93]+
              paired(93,[226,277,37,84,118,143,98])),
    (2022,1518,[144,156,156,52,144,156,(144,52),(156,144),(156,52),(156,144,52)]),
    (2032,1528,[112,59,(112,59),59,112,59,112,(112,59)]),
    (2040,1536,[307,(307,155),155,307,(307,155),307,155,307,155,(307,155)]),
    (2050,1546,[99,8,(8,99),99,99,8,8,99,8,(8,99)]),
    (None,1556,[118,113,127,(118,113,127),(118,113),(118,127),(113,127),
                (118,113,127),118,113,127,(118,113,127)]),
    (2060,1568,[119,76,119,119,119,(119,76),76,76,76]),
    (2069,1577,[213]*11),
    (2080,1588,[285]*11),
    (2170,1678,[(65,296),296,65,(65,296)]*2),
    (2189,1697,[206]),
    (2214,1719,[52,52]),
    (2226,1734,APO*2),
    (2243,1751,[(68,292),(161,292),292,68,161,(68,292),(161,292)]),
    (None,1759,[(299,51),299,51]*2+[(299,51)]),
    (2264,1772,[(329,250)]),
    (2390,None,[113,118]),
    (2454,1960,['selection']),
    (2482,None,[84,235]),
]
# Remaining partners of already known limited pickups. CN preserved the
# displaced April 4 banner ID when it reopened on April 16.
RUNS += [
    (45000166,None,[(85,84),(12,84,85,51,70)]),
    (696,206,[(51,114,62)]),
    (45000202,None,paired(90,[2,8,59,60,62,65,75,76])),
    (45000223,None,paired(93,[52,37,77])),
    (45000241,None,[(85,84)]),
    (45000248,None,[(85,84)]),
    (352,None,[(127,2),(127,59),(127,8),(127,65),(127,76,77),(127,97,99,98)]),
    (373,None,[(136,99)]),
    (873,None,[(196,8)]),
    (1166,683,[(108,37)]),
    (1168,685,[(108,2)]),
    (1335,839,paired(156,[206,52,77,143,235,84,98,37,226,118,85,212])),
    (1394,905,[(247,85)]),
    (1496,996,[(112,224)]),
    (1501,1001,[(112,224)]),
    (1646,1006,[(160,118)]),
    (1649,1009,[(160,118)]),
    (1676,1189,[(250,209),(250,235)]),
    (1826,1322,[(270,232),(270,97)]),
    (1834,1330,[(270,232),(270,97)]),
    (1912,1408,[(303,99),(303,98),303,(303,99),99,(303,98),98,303,(303,99),(303,98)]),
    (2125,1633,[(314,278),(314,212),314,(314,274),(314,201),(314,235),
                (314,226),(314,224),(314,244)]),
]
for starts, partner in [
    ([(261,None),(267,None)], (12,2)),
    ([(n,None) for n in (272,274,276,278)], (108,37)),
    ([(n,None) for n in (1507,1511,1512,1514)], (270,97)),
    ([(1522,1029),(1525,1032),(1528,1035)], (272,274)),
    ([(1555,1062),(1558,1065),(1560,1067)], (234,62)),
    ([(1562,None),(1565,None),(1568,None)], (139,189)),
    ([(1852,1348),(1856,1352),(1862,1358)], (295,296)),
    ([(1936,1432),(1939,1435)], (280,8)),
    ([(2015,1511),(2018,1514)], (198,62)),
    ([(2270,1778),(2274,1782)], (198,306)),
]:
    RUNS.extend((cn,jp,[partner]) for cn,jp in starts)


def schedules(cn_runs):
    for _, first, seq in cn_runs:
        yield first, JP_EQUIVALENTS[first], seq
    yield from RUNS


def apply_archive(catalog, cn_runs):
    units = catalog['units']
    ids = {u[2]: int(sid) for sid, u in units.items()}
    for region in ('CN','JP'):
        db = catalog['pools'][region]
        extras = catalog['soloExtras'][region]
        shared = catalog.setdefault('sharedPickups', {}).setdefault(region, {})
        seen = set()

        def assign(key, item):
            row = db[key]
            if key in seen or row[0] not in ('limited','selection'):
                raise ValueError((region,key,row))
            seen.add(key)
            if item == 'selection':
                if row[3] or key in extras:
                    raise ValueError((region,key,row))
                row[0] = item
                row[3:] = [[],False,False]
                return
            numbers = item if isinstance(item,tuple) else (item,)
            picked = [ids[no] for no in numbers]
            limited = [sid for sid in picked if units[str(sid)][3]]
            if not set(row[3]).issubset(limited) or (key in extras and extras[key] not in picked):
                raise ValueError((region,key,row,numbers))
            row[3:] = [limited,len(picked)>1,False]
            extras.pop(key,None)
            if len(picked)>1:
                shared[key] = picked
            elif not limited:
                extras[key] = picked[0]

        for cn,jp,seq in schedules(cn_runs):
            start = cn if region=='CN' else jp
            if start is None:
                continue
            for i,item in enumerate(seq,start):
                assign(str(5000000+i if region=='CN' else 50000001+10*i),item)
        if region=='JP':
            # Amazones uses the final digit for its rotations.
            for gid in (50010701,50010704,50010707):
                assign(str(gid),(139,189))
        if region=='CN' and '500008' in db:
            # Inferred chapter variant, not an independently confirmed SSR pickup.
            # Keep an upstream row if one becomes available.
            db.setdefault('500009', ['story','巴比伦尼亚推荐召唤（七章通关后，推定）',
                                     db['500008'][2],[],False,True])
        for key,row in db.items():
            if row[0]!='limited' or row[3] or key in extras or key in shared:
                continue
            title = row[1]
            if '剧情池' in title:
                row[0]='story'
            elif any(s in title for s in ('职介区别','职阶召唤','职阶区别','クラス別')):
                row[0]='class'
            elif any(s in title for s in ('OVER THE SAME SKY','英霊肖像','英霊極点','英灵极点推荐召唤','简中版10周年专属PV纪念召唤')):
                row[0]='selection'
            else:
                continue  # Future banners need their own evidence.
            row[3:] = [[],False,False]
