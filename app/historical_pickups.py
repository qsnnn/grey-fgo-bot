"""CN pickup repairs, indexed by mstGacha id minus 5000000.

Use exact release order within each CN campaign. Numbers are collection
numbers, never names. A tuple includes co-featured permanent/story SSRs, so
the limited-only ranking must NOT treat the remaining target as a solo UP.
Event keys correspond to chaldea-center/chaldea-data dist/wiki.summons.*
(mcLink -> Mooncell CN dates, noticeLink -> publisher's rate-up schedule).
"""
# Each run is (first offset, roster in successive banners). Repeated rosters
# represent SR / CE rotations where the SSR stayed the same.
CN_RUNS = [
    # https://wap.gamersky.com/sygl/Content-1027782_2.html
    ('2017_fojhrv', 580, [155]+[(155,n) for n in [2,59,62,75,97,113]]+
                          [155]*3+[(155,n) for n in [8,60,65,76,99,119,144]]),
    ('2017_2017summer02', 732, [179]*4),
    ('2018_karanokyoukai', 943, [91] * 9),
    ('2018_1200man', 952, [167] * 10),
    ('2018_cbc2018_pu', 962, [160,(160,84),(160,85),(160,37),(160,98),160,
                              (160,77),(160,52),(160,118),(160,143),160]),
    ('2018_winterfes2018_ca', 973, [(118,139),118,139,118,139,(118,139),118,139,118,139,(118,139)]),
    ('2018_re_saberwars', 984, [86,(86,2),(86,8),(86,76),86]),
    ('2018_re_tenjiku', 1007, [(37,113)]),
    ('2018_kogetsukan', 1040, [173]*9),
    ('2018_re_maiji', 1049, [161]*9),
    ('2018_1300man', 1059, [128]*9),
    ('2018_teito_pu', 1084, [209]*7),
    ('2018_re_2017summer', 1091, [175]*9),
    ('2018_re_2017summer02', 1100, [179]*4),
    ('2018_goetterdaemmerung', 1110, [213,88,213,(213,88)]),
    ('2018_3rd_pickup', 1114, [215,(215,2),(215,8),(215,76),(215,99),(215,97),
                        (215,118),(215,144),(215,173),215,(215,59),(215,65),
                        (215,77),(215,98),(215,119),(215,143)]),
    ('2018_2018summer_pu', 1138, [216]*9),
    ('2018_2018summer_pu2', 1147, [96]),
    ('2018_2018summer_pu3', 1148, [220]*7),
    ('2018_1400man', 1155, [129]*7),
    ('2018_kyoumafu2018', 1187, [(112,114),112,114,(112,114),112,114,(112,114)]),
    ('2018_intermission7', 1194, [(98,99)]),
    ('2018_halloween2018', 1201, [224]*4),
    ('2018_1500man', 1212, [195]*7),
    ('2018_re_christmas2017', 1219, [196,(143,196),143,8,196,143,196]),
    ('2018_winterfes2018_pu', 1241, [212]*7),
    ('2019_enmatei', 1249, [234,234,234,(234,62),62,234,234,(234,62),62,234,234,234]),
    ('2019_newyear2019_pu', 1262, [12,175,139,213,70,106,198]*2),
    ('2019_enmatei2', 1276, [235]*7),
    ('2019_prisma_re_install_pu', 1283, [136]*5 + [99,136,(136,99)]),
    ('2019_valentine2019_pu', 1291, [237]+[(237,n) for n in [8,60,119,144,201,189,224,2,232]]+
                              [237]+[(237,n) for n in [97,99,113,75,59,76,65,62,169]]),
    ('2019_re_extraccc_pu', 1312, [163]*8),
    ('2019_re_extraccc_pu2', 1320, [238]*7),
    ('2019_labyrinth_o_pu2', 1328, [167,169,(167,169),167,169,(167,169)]),
    ('2019_re_teito_pu', 1352, [209]*3+[(209,161)]*4+[209]*4+[(209,161)]),
    ('2019_re_2018summer_pu', 1401, [216]*7),
    ('2019_re_2018summer_pu2', 1408, [96]),
    ('2019_re_2018summer_pu3', 1409, [220]*4),
    ('2019_4th_pickup', 1415, [253,(253,201),(253,212),(253,224),(253,235),
                               (253,226),253,253,(253,169),253,253]),
    ('2018_stage_ca_0226', 1434, [119,76]+[(76,119)]*4+[119,76,(119,76)]),
    ('2019_2019summer_pu2', 1460, [265]*7),
    ('2020_valentine2020_pu', 1576, [276]+[(276,n) for n in [8,60,119,274,201,189,97,224,2,232]]+
                              [276]+[(276,n) for n in [144,113,75,59,76,99,62,244,65,169]]),
    ('2020_5th_pickup', 1754, [284,253,284,253,284,253,284]),
    ('2020_2020summer_pu1', 1777, [285]*11),
    ('2021_valentine2021_pu', 1940, [305]+[(305,n) for n in [8,60,119,274,201,189,97,224,2,300,144]]+
                                    [305]+[(305,n) for n in [113,75,59,278,232,99,62,244,76,65,169]]),
    ('2021_akihabara_explosion_pu', 2000, [306,(306,90),90,306,(306,189),189,306,(306,90),90,306,(306,189),189,306]),
    ('2021_2021summer_pu1', 2178, [317]*11),
]


def apply_cn_pickups(catalog):
    """Backward-compatible build hook. Both regions share the archive."""
    from pickup_archive import apply_archive
    apply_archive(catalog, CN_RUNS)
