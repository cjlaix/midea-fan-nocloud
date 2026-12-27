# midea-fan-nocloud

Put a Midea or BUGU (布谷) Wi-Fi fan on your network and get the token and key that
Home Assistant needs, with **no Midea app, no account and no Chinese phone number**.

Tested on the **BUGU F1** and **Midea FS40**.

> [!WARNING]
> **Do not turn the fan's internet access back on.** Its token and key will stop working, and you will have
> to get a new token and key and add the fan to Home Assistant again.
>
> **The fan will constantly go offline for a few seconds.** With its internet blocked, it drops out about
> every 3 minutes, then comes back by itself. See [What to expect afterwards](#what-to-expect-afterwards).

> **All credit for the original work goes to [Bedz01](https://github.com/Bedz01).**
> The app-free setup and the no-account key come from
> [midea-ac-nocloud](https://github.com/Bedz01/midea-ac-nocloud), made for Midea air conditioners.
> This repo adapts that work for fans. If it helps you, please star the original project.

Changes made for fans:

- runs on Windows and macOS as well as Linux
- supports BUGU hotspots and older modules that reply differently
- adds `find`, which lists the Midea devices on your network
- prints the values for Home Assistant's Midea AC LAN integration

## The important bit: block the internet first

The fan accepts a key made from your Wi-Fi name, password and its own MAC address. On both
fans tested here, that key was **refused** while the fan had internet access, and **accepted**
after this:

1. Block the fan's internet access in your router (keep local access).
2. Reset the fan or put it back in pairing mode (see below for the FS40).
3. Get it back on your Wi-Fi.
4. Run `key`.

**Resetting the Midea FS40:**

1. With its internet blocked, hold the power button for about 5 seconds until the buzzer beeps twice.
2. Unplug the fan, then plug it back in. It rejoins your Wi-Fi by itself.
3. Run `key` to get the token and key.

This worked even though the FS40 had already been added to the Midea app and had been online, so you
don't need a brand-new fan.

The likely reason is that the module registers itself with Midea's cloud when it can reach it.
Leave the internet blocked afterwards.

## What to expect afterwards

- **The fan constantly goes offline for a few seconds:** with its internet blocked, the fan's Wi-Fi module restarts about every 3 minutes. Home
  Assistant shows the fan as unavailable for about 10 to 20 seconds each time, and a command sent during
  a drop may not go through. Both fans tested here do this.
- **Do not turn the internet access back on:** the token and key stop working and you need new ones. When
  the FS40 got its internet access back, it refused its key within minutes and stayed offline in Home
  Assistant.

**To recover if that happens:** remove the fan from Home Assistant, block its internet, reset it as above,
run `key` again and add it back with the new values. `key` prints a different token and key each time,
which is normal.

## Tested on

| Fan | Model code | Subtype | Hotspot | Flags | `wifi` step | Key |
|---|---|---|---|---|---|---|
| BUGU F1 (布谷 BG-F1) | `BGF10000` | 15 | `bugu_fa_XXXX`, open, at `172.31.254.250` | `00 00` | Works | Accepted after blocking internet and pairing again |
| Midea FS40 | `560011B3` | 0 | `midea_fa_XXXX`, at `192.168.1.1` | `bf 05` | Not supported (needs region/server fields) | Accepted after blocking internet and resetting |

The FS40 was already on Wi-Fi through the Midea app, so it only needed `find` and `key`. Only these two fans have been
tested, so please open an issue with your results. Leave out your token, key, Wi-Fi details and
full serial number.

## Usage

You need Python 3.9+ and a 2.4 GHz WPA2 network.

```
pip install pycryptodome
```

**1. Put the fan on your Wi-Fi** (skip this if it's already on)

Put the fan in pairing mode, unplug any network cable, turn off any VPN and join the fan's
hotspot. If it asks for a password, try `12345678`.

```
python midea_fan_setup.py check     # read-only, changes nothing
python midea_fan_setup.py wifi      # sends your Wi-Fi details to the fan
```

If the fan isn't found, add the hotspot's gateway address: `check 172.31.254.250`.

**Finding your router's BSSID**

`wifi` may ask for your router's 2.4 GHz BSSID, which looks like `aa:bb:cc:dd:ee:ff`. On Windows
and Linux you can look it up while connected to the fan's hotspot.

Windows:

```
netsh wlan show networks mode=bssid
```

Linux (NetworkManager):

```
nmcli -f SSID,BSSID,CHAN,SIGNAL dev wifi list
```

macOS: join your own Wi-Fi, then hold Option and click the Wi-Fi icon in the menu bar.

Find your Wi-Fi name and copy the BSSID of the **2.4 GHz** entry (channel 1 to 13), not the 5 GHz one.
Note the channel too, as `wifi` may ask for it. If there are several 2.4 GHz entries, such as with a mesh
system, use the one with the strongest signal near the fan. On Windows, if your Wi-Fi isn't listed, click
the Wi-Fi icon in the taskbar to rescan. If it mentions location permission, turn on Location services.

**2. Get the token and key**

Rejoin your own Wi-Fi, then:

```
python midea_fan_setup.py find
python midea_fan_setup.py key 192.168.x.x
```

> **Note: if it fails to get the token and key** ("The fan refused the key"), block the fan's internet
> access in your router, reset the fan, wait for it to rejoin your Wi-Fi, then run `key` again.
> On the Midea FS40, reset it by holding the power button for about 5 seconds until it beeps twice, then
> unplug it and plug it back in.
> Leave the internet blocked afterwards.

**3. Add it to Home Assistant**

Install [Midea AC LAN](https://github.com/wuwentao/midea_ac_lan) from HACS, add the integration,
choose manual setup and enter the values `key` printed. Give the fan a fixed IP in your router.

## Troubleshooting

- **"The fan refused the key"**: check the Wi-Fi name and password, then follow the four steps above.
- **The fan goes unavailable every few minutes**: this is a side effect of blocking its internet. See
  [What to expect afterwards](#what-to-expect-afterwards).
- **It worked, then went offline and stayed offline**: check that its internet is still blocked, then
  follow the recovery steps above.
- **You changed your Wi-Fi name or password**: the key is made from them, so set the fan up again.
- **"STOP: the module wants region/server fields"**: `wifi` can't set up this module yet. If the fan
  is already on your Wi-Fi, `key` may still work.

## Security

- Keep the token and key private. Anyone on your network who has them can control the fan, and they
  could be used to test guesses at your Wi-Fi password.
- During `wifi`, your Wi-Fi password is protected only by a publicly known Midea key, and some fan
  hotspots are open.

## Credits

- **[Bedz01](https://github.com/Bedz01), creator of
  [midea-ac-nocloud](https://github.com/Bedz01/midea-ac-nocloud)**: worked out and documented the
  app-free Wi-Fi setup and the no-account key. `midea_fan_setup.py` is adapted from their
  `provision.py` and protocol notes, under the MIT licence.
- [mill1000/midea-msmart](https://github.com/mill1000/midea-msmart) (msmart-ng): the packet format and
  V3 protocol work that midea-ac-nocloud builds on.
- [midea-lan/midea-local](https://github.com/midea-lan/midea-local) and
  [wuwentao/midea_ac_lan](https://github.com/wuwentao/midea_ac_lan): device discovery and Home Assistant
  support.

Not affiliated with Midea. Provided as is, at your own risk. MIT licensed, see [LICENSE](LICENSE).
