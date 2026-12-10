#!/usr/bin/python3
# Copyright (c) 2026 Peter Varkoly <pvarkoly@cephalix.eu> Nuremberg, Germany.  All rights reserved.
#
# Exports the CRANIX objects groups, users, hwconfs, rooms and devices to CSV files.
# The files are written with s semicolon as separator and can be imported again with
# the corresponding CRANIX import functions.
#
# The columns of the exported files are:
#
#   groups.csv   name;description;groupType
#   <role>.csv   uid;surName;givenName;birthDay;uuid;msQuota;fsQuota;classes
#   hwconfs.csv  name;description;deviceType
#   rooms.csv    name;hwconf;description;count;control;type;places;rows;startip
#   devices.csv  room;mac;serial;inventary;locality;hwconf;owner;name;ip;wlanmac;wlanip;row;place

import sys
from argparse import ArgumentParser
from pathlib import Path

from cranix import api

# The netMask -> device count mapping of the Rooms table (de.cranix.dao.Room).
NM_TO_COUNT = {
    0: 0, 31: 2, 30: 4, 29: 8, 28: 16, 27: 32, 26: 64, 25: 128,
    24: 256, 23: 512, 22: 1024, 21: 2048, 20: 4096, 19: 8192,
}

ALL_OBJECTS = ("groups", "users", "hwconfs", "rooms", "devices")

USER_HEADER = ("uid", "surName", "givenName", "birthDay", "uuid",
               "msQuota", "fsQuota", "classes")

GROUP_HEADER = ("name", "description", "groupType")

HWCONF_HEADER = ("name", "description", "deviceType")

ROOM_HEADER = ("name", "hwconf", "description", "count", "control",
               "type", "places", "rows", "startip")

DEVICE_HEADER = ("room", "mac", "serial", "inventary", "locality", "hwconf",
                 "owner", "name", "ip", "wlanmac", "wlanip", "row", "place")


def cell(value):
    """Return a CSV field.

    The CRANIX import functions split the lines naively on the semicolon, so
    values must not contain the separator or line breaks.
    """
    if value is None:
        return ""
    return str(value).replace(";", ",").replace("\r", " ").replace("\n", " ")


def write_row(fp, values):
    fp.write(";".join(cell(value) for value in values) + "\n")


def export_groups(client, out_dir):
    groups = client.groups_all()
    with open(out_dir / "groups.csv", "w", encoding="utf-8") as fp:
        fp.write(";".join(GROUP_HEADER) + "\n")
        for group in groups:
            write_row(fp, (group.get("name"),
                           group.get("description"),
                           group.get("groupType")))
    return len(groups)


def _write_user_file(out_dir, role, users):
    with open(out_dir / (role + ".csv"), "w", encoding="utf-8") as fp:
        fp.write(";".join(USER_HEADER) + "\n")
        for user in users:
            # classes is delivered comma separated but the import expects a
            # space separated list.
            classes = cell(user.get("classes")).replace(",", " ")
            write_row(fp, (user.get("uid"),
                           user.get("surName"),
                           user.get("givenName"),
                           user.get("birthDay"),
                           user.get("uuid"),
                           user.get("msQuota"),
                           user.get("fsQuota"),
                           classes))
    return len(users)


def export_users(client, out_dir, role=None):
    if role:
        users = client.users_by_role(role)
        return _write_user_file(out_dir, role, users)
    users = client.users_all()
    by_role = {}
    for user in users:
        by_role.setdefault(user.get("role", ""), []).append(user)
    count = 0
    for role_name in sorted(by_role):
        if not role_name:
            continue
        count += _write_user_file(out_dir, role_name, by_role[role_name])
    return count


def export_hwconfs(client, out_dir):
    hwconfs = client.hwconfs_all()
    with open(out_dir / "hwconfs.csv", "w", encoding="utf-8") as fp:
        fp.write(";".join(HWCONF_HEADER) + "\n")
        for hwconf in hwconfs:
            write_row(fp, (hwconf.get("name"),
                           hwconf.get("description"),
                           hwconf.get("deviceType")))
    return len(hwconfs)


def _hwconf_names(client):
    return {hwconf["id"]: hwconf.get("name", "") for hwconf in client.hwconfs_all()}


def export_rooms(client, out_dir):
    rooms = client.rooms_all()
    hwconf_names = _hwconf_names(client)
    with open(out_dir / "rooms.csv", "w", encoding="utf-8") as fp:
        fp.write(";".join(ROOM_HEADER) + "\n")
        for room in rooms:
            write_row(fp, (room.get("name"),
                           hwconf_names.get(room.get("hwconfId")),
                           room.get("description"),
                           NM_TO_COUNT.get(room.get("netMask"), ""),
                           room.get("roomControl"),
                           room.get("roomType"),
                           room.get("places"),
                           room.get("rows"),
                           room.get("startIP")))
    return len(rooms)


def _owner_uid(device, user_id_to_uid):
    creator = device.get("creator")
    if isinstance(creator, dict) and creator.get("uid"):
        return creator["uid"]
    return user_id_to_uid.get(device.get("creatorId"), "")


def export_devices(client, out_dir, room=None):
    devices = client.devices_all()
    room_id_to_name = {r["id"]: r.get("name", "") for r in client.rooms_all()}
    hwconf_names = _hwconf_names(client)
    user_id_to_uid = {u["id"]: u.get("uid", "") for u in client.users_all()}
    count = 0
    with open(out_dir / "devices.csv", "w", encoding="utf-8") as fp:
        fp.write(";".join(DEVICE_HEADER) + "\n")
        for device in devices:
            room_name = room_id_to_name.get(device.get("roomId"), "")
            if room and room_name != room:
                continue
            write_row(fp, (room_name,
                           device.get("mac"),
                           device.get("serial"),
                           device.get("inventary"),
                           device.get("locality"),
                           hwconf_names.get(device.get("hwconfId")),
                           _owner_uid(device, user_id_to_uid),
                           device.get("name"),
                           device.get("ip"),
                           device.get("wlanMac"),
                           device.get("wlanIp"),
                           device.get("row"),
                           device.get("place")))
            count += 1
    return count


def parse_args(argv=None):
    parser = ArgumentParser(description="Export CRANIX objects to CSV files.")
    parser.add_argument("--objects", default="",
                        help="Comma separated list of the objects to export: "
                             "groups,users,hwconfs,rooms,devices. If not set all "
                             "objects will be exported.")
    parser.add_argument("--role", default="",
                        help="Export only the users of this role.")
    parser.add_argument("--room", default="",
                        help="Export only the devices of this room.")
    parser.add_argument("--output", default=".",
                        help="The output directory. Default: the current directory.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    if args.objects:
        objects = [obj.strip() for obj in args.objects.split(",") if obj.strip()]
        unknown = [obj for obj in objects if obj not in ALL_OBJECTS]
        if unknown:
            print("Unknown object(s): {0}".format(", ".join(unknown)), file=sys.stderr)
            print("Valid objects are: {0}".format(", ".join(ALL_OBJECTS)), file=sys.stderr)
            return 2
    else:
        objects = list(ALL_OBJECTS)

    if args.role and "users" not in objects:
        print("Warning: --role is ignored because 'users' is not exported.", file=sys.stderr)
    if args.room and "devices" not in objects:
        print("Warning: --room is ignored because 'devices' is not exported.", file=sys.stderr)

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    client = api.CrxApi()
    try:
        if "groups" in objects:
            print("Exported {0} groups.".format(export_groups(client, out_dir)))
        if "users" in objects:
            print("Exported {0} users.".format(export_users(client, out_dir, args.role or None)))
        if "hwconfs" in objects:
            print("Exported {0} hwconfs.".format(export_hwconfs(client, out_dir)))
        if "rooms" in objects:
            print("Exported {0} rooms.".format(export_rooms(client, out_dir)))
        if "devices" in objects:
            print("Exported {0} devices.".format(export_devices(client, out_dir, args.room or None)))
    except api.CrxApiError as error:
        print("CRANIX API error: {0}".format(error), file=sys.stderr)
        return 1
    print("Export finished in {0}".format(out_dir.resolve()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
