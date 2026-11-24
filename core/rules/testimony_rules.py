"""Правила сокрытия чужих поступков в показаниях."""

from ..models.entities import Character


def will_cover_for(speaker: Character, subject: Character, proven_cult_ids: set[str]) -> bool:
    if speaker.char_id == subject.char_id:
        return True
    if subject.char_id in speaker.enemy_ids:
        return False

    is_love = (speaker.love_id == subject.char_id)
    is_friend = (subject.char_id in speaker.friend_ids)
    same_l1 = (speaker.layer1_faction != "civilian" and speaker.layer1_faction == subject.layer1_faction)
    same_cult = (speaker.layer2_faction == "cult" and subject.layer2_faction == "cult")

    if subject.char_id in proven_cult_ids:
        if is_love and speaker.player_relation < 80:
            return True
        return False

    return bool(is_love or is_friend or same_l1 or same_cult)
