"""遊戲版場景：以掃描網格與原始錄影為參考，重建成方塊格局＋參數化家具＋照片材質的輕量模型。座標同掃描的 scene.glb（glTF：Y 上、公尺）。"""


def add_parser(sub) -> None:
    from scan.game.room import add_parser as room_parser

    room_parser(sub)
