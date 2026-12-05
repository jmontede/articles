---
date:
  created: 2026-12-03
title: Guia diagnosi Xarxa DNS a Debian i Windows Server
author: jmong
layout: post
summary: GUIA resolució problemes DHCP i DNS
categories:
  - Activitats
tags:
  - smx
  - dns
---
# Guia de diagnosi i verificació de la infraestructura de xarxa i DNS

## Debian 13 i Windows Server 2022 ---  SMX

**Objectiu:** Ajudar a localitzar errors de configuració o de funcionament en els servidors Debian i Windows abans de modificar res.
La guia segueix un ordre de diagnosi: primer la xarxa, després l'encaminament i el DHCP, i finalment el DNS.

> **Important:** substitueix `X` pel número de xarxa assignat. Els exemples amb `X=0` corresponen al meu entorn de proves. No copiïs literalment les adreces `172.16.0.x` si la teva xarxa és una altra.

------------------------------------------------------------------------

## 0. Esquema de referència i responsabilitats

### 0.1. Adreçament del laboratori

  ------------------------------------------------------------------------
  Element                     Adreça d'exemple (X=0) Funció
  --------------------- ---------------------------- ---------------------
  Xarxa LAN                          `172.16.0.0/24` Xarxa interna del laboratori

  Debian 13                             `172.16.0.1` Encaminador, NAT, DHCP i DNS secundari

  Windows Server 2022                   `172.16.0.2` DNS primari

  Clients                 `172.16.0.10–172.16.0.254` Reben la configuració per DHCP

  Domini local                          `2smx.local` Zona DNS directa

  Zona inversa               `0.16.172.in-addr.arpa` Zona DNS inversa
  ------------------------------------------------------------------------

### 0.2. Funcions de cada servidor

**Debian 13** 
Interfície WAN: rep per DHCP la configuració de la xarxa externa d'IsardVDI. 
Interfície LAN: adreça estàtica `172.16.X.1/24`. 
Encaminament IPv4 i NAT: permet als clients sortir a Internet. 
Kea DHCP: assigna adreces IP, passarel·la, DNS i domini als clients. 
BIND9: servidor DNS secundari de les zones directa i inversa.

**Windows Server 2022** 
Interfície LAN: adreça estàtica `172.16.X.2/24`. 
DNS: servidor primari de les zones directa i inversa. 
Permet les transferències de zona cap a Debian. 
No necessita Active Directory per exercir el rol DNS.

**Clients** 
Una única interfície connectada a la LAN. 
Obtenen IP, passarel·la, DNS i domini mitjançant DHCP. 
Han de poder resoldre noms locals i dominis externs.

### 0.3. Ordre recomanat de diagnosi

No comencis modificant fitxers de qualsevol forma. Segueix aquest ordre:

1.  Comprovar les adreces IP i les interfícies.
2.  Comprovar la connectivitat entre els equips.
3.  Comprovar l'encaminament i la sortida a Internet.
4.  Comprovar Kea DHCP i la configuració rebuda pels clients.
5.  Comprovar Windows DNS primari.
6.  Comprovar les transferències i el funcionament de BIND9 secundari.
7.  Comprovar la resolució DNS directa, inversa i externa.

------------------------------------------------------------------------

# A. SERVIDOR DEBIAN 13

Executa les ordres des del terminal del servidor Debian. Per a les ordres que necessiten privilegis, utilitza `sudo`.

## A1. Identificació de les interfícies de xarxa

- [ ] Identifica les interfícies i comprova que existeixen:

``` bash
ip -br link
ip -br address
```

Resultat orientatiu:

``` text
lo       UNKNOWN        127.0.0.1/8
enp1s0   UP             adreça_WAN/...
enp2s0   UP             172.16.X.1/24
enp3s0   UP             ...
```

En aquest laboratori, habitualment: 
- `enp1s0`: WAN, xarxa externa d'IsardVDI. 
- `enp2s0`: LAN interna. 
- `enp3s0`: interfície VPN, si està present.

- [ ] Comprova que la LAN té l'adreça correcta:

``` bash
ip -4 address show dev enp2s0
```

Ha d'aparèixer `172.16.X.1/24`.

- [ ] Comprova les rutes:

``` bash
ip route
ip rule
```

Cal verificar que: 
- La xarxa `172.16.X.0/24` està connectada directament a la interfície LAN. 
- Hi ha una ruta per defecte cap a la xarxa externa a través de la WAN. 
- No hi ha una ruta per defecte incorrecta a través de la LAN. 
- Si hi ha una VPN, comprova que no hagi canviat inesperadament la ruta per defecte.

**Si falla:** revisa quin gestor administra cada interfície abans de tocar cap configuració. 
En aquest entorn s'ha treballat amb `ifupdown` per a `enp1s0` i `enp2s0`, i NetworkManager per a `enp3s0`. 
No desactivis NetworkManager, dhcpcd ni cap servei de xarxa sense identificar abans què gestiona cada interfície.

## A2. Fitxer `/etc/network/interfaces`

**Fitxer del servidor Debian:** `/etc/network/interfaces`.

- [ ] Consulta la configuració:

``` bash
sudo cat /etc/network/interfaces
```

Estructura de referència:

``` ini
# Loopback
auto lo
iface lo inet loopback

# WAN: NAT d'IsardVDI
allow-hotplug enp1s0
iface enp1s0 inet dhcp

# LAN interna
auto enp2s0
allow-hotplug enp2s0
iface enp2s0 inet static
    address 172.16.X.1
    netmask 255.255.255.0
```

Comprova: 
- El nom de les interfícies coincideix amb el resultat d'`ip -br link`. 
- La WAN està configurada per DHCP. 
- La LAN té una IP estàtica correcta. 
- La LAN no té una passarel·la per defecte. 
- No hi ha dues configuracions contradictòries per a la mateixa interfície.

- [ ] Revisa si hi ha fitxers addicionals inclosos:

``` bash
ls -lah /etc/network/interfaces.d/
```

Si hi ha fitxers, comprova que no dupliquin o contradiguin la configuració principal.

**No facis un `systemctl restart networking` remotament si depens
d'aquesta connexió per administrar el servidor.** 
Un error pot tallar l'accés.

## A3. Fitxer `/etc/hosts`

**Fitxer del servidor Debian:** `/etc/hosts`.

- [ ] Consulta'l:

``` bash
cat /etc/hosts
```

Exemple orientatiu:

``` text
127.0.0.1       localhost
172.16.X.1     srvdhcp.2smx.local srvdhcp
172.16.X.2     srvwin.2smx.local srvwin
::1             localhost ip6-localhost ip6-loopback
ff02::1         ip6-allnodes
ff02::2         ip6-allrouters
```

Comprova: 
- `srvdhcp` apunta a la IP del servidor Debian. 
- `srvwin` apunta a la IP del Windows Server. 
- No hi ha entrades antigues amb adreces equivocades. 
- Evita definir el mateix nom de servidor amb adreces diferents, per exemple a `127.0.1.1` i a la IP LAN, si això pot confondre les comprovacions.

`/etc/hosts` només afecta la resolució local del mateix Debian. No crea registres a BIND9 ni substitueix les zones DNS.

## A4. Resolució local: `/etc/resolv.conf`

**Fitxer del servidor Debian:** `/etc/resolv.conf`.

- [ ] Consulta el fitxer i comprova si és un enllaç simbòlic:

``` bash
ls -l /etc/resolv.conf
cat /etc/resolv.conf
```

Quan BIND9 local és el resolvedor del mateix Debian, la configuració esperada és semblant a:

``` text
search 2smx.local
nameserver 127.0.0.1
```

Comprova: 
- El servidor DNS local és `127.0.0.1`. 
- El domini de cerca és `2smx.local`. 
- No s'estan imposant com a DNS principals els servidors externs rebuts de la WAN si l'objectiu és utilitzar BIND9 local.

- [ ] Comprova qui gestiona el fitxer:

``` bash
ps aux | grep -E 'dhcpcd|dhclient|systemd-resolved' | grep -v grep
systemctl status systemd-resolved --no-pager
```

Si `/etc/resolv.conf` indica que ha estat generat per `dhcpcd`, revisa també:

**Fitxer del servidor Debian:** `/etc/dhcpcd.conf`.

``` bash
sudo cat /etc/dhcpcd.conf
```

No eliminis ni desactivis el client DHCP de la WAN per corregir els DNS: la interfície externa necessita continuar obtenint la seva configuració.
Primer identifica quin procés escriu `/etc/resolv.conf` i aplica-hi una solució coherent.

## A5. Comprovar BIND9 com a resolvedor local

- [ ] Comprova l'estat del servei:

``` bash
sudo systemctl status bind9 --no-pager
```

- [ ] Comprova que BIND escolta al port DNS:

``` bash
sudo ss -lntup | grep ':53'
```

Cal trobar el procés `named` escoltant a les adreces configurades, habitualment `127.0.0.1` i `172.16.X.1`, tant per UDP com per TCP.

- [ ] Comprova que el mateix Debian pot resoldre un nom local:

``` bash
dig @127.0.0.1 srvdhcp.2smx.local A +noall +comments +answer
```

- [ ] Comprova la resolució externa:

``` bash
dig @127.0.0.1 www.google.com A +noall +comments +answer
```

Si la consulta local funciona però l'externa no, revisa els reenviadors
(*forwarders*) i la sortida a Internet.

## A6. Forwarders de BIND9

**Fitxer del servidor Debian:** `/etc/bind/named.conf.options`.

- [ ] Consulta les opcions:

``` bash
sudo cat /etc/bind/named.conf.options
```

Exemple orientatiu de configuració:

``` bind
options {
    directory "/var/cache/bind";

    recursion yes;
    allow-query { localhost; 172.16.X.0/24; };
    allow-recursion { localhost; 172.16.X.0/24; };

    listen-on { 127.0.0.1; 172.16.X.1; };
    listen-on-v6 { none; };

    forwarders {
        1.1.1.1;
        9.9.9.9;
    };

    forward only;

    dnssec-validation auto;
};
```

Comprova: 
- `listen-on` inclou localhost i la IP LAN de Debian. 
- `allow-query` permet les consultes dels clients de la LAN. 
- `allow-recursion` permet la recursió als clients autoritzats. 
- Els reenviadors són accessibles. 
- `forward only` indica que BIND envia les consultes externes als reenviadors, sense intentar resoldre-les directament.

- [ ] Valida la configuració:

``` bash
sudo named-checkconf
```

Si no mostra cap missatge, la sintaxi és correcta. Això no garanteix que els reenviadors siguin accessibles ni que la resolució funcioni: Prova-ho amb `dig`.

## A7. IPv4 forwarding

**Fitxer del servidor Debian:** `/etc/sysctl.conf` o un fitxer de `/etc/sysctl.d/`.

- [ ] Comprova si l'encaminament IPv4 està activat:

``` bash
sysctl net.ipv4.ip_forward
```

Resultat esperat:

``` text
net.ipv4.ip_forward = 1
```

- [ ] Consulta on està configurat:

``` bash
grep -Rni 'net.ipv4.ip_forward' /etc/sysctl.conf /etc/sysctl.d/
```

La configuració persistent habitual és:

``` text
net.ipv4.ip_forward=1
```

en un fitxer de `/etc/sysctl.d/` o a `/etc/sysctl.conf`.

Si el valor és `0`, Debian no encaminarà el trànsit IPv4 entre la LAN i
la WAN.

## A8. nftables: filtratge i NAT

**Fitxer del servidor Debian:** `/etc/nftables.conf`.

- [ ] Comprova que el servei està actiu:

```bash
sudo systemctl status nftables --no-pager
```

- [ ] Consulta les regles carregades:

```bash
sudo nft list ruleset
```

Exemple simplificat de referència per al servidor Debian:

```nft
#!/usr/sbin/nft -f

flush ruleset

table inet filter {
    chain input {
        type filter hook input priority filter;
        policy accept;
    }

    chain forward {
        type filter hook forward priority filter;
        policy drop;

        ct state established,related accept
        iifname "enp2s0" oifname "enp1s0" accept
    }

    chain output {
        type filter hook output priority filter;
        policy accept;
    }
}

table ip nat {
    chain postrouting {
        type nat hook postrouting priority srcnat;
        oifname "enp1s0" ip saddr 172.16.X.0/24 masquerade
    }
}
```

- [ ] Comprova el fitxer persistent:

```bash
sudo cat /etc/nftables.conf
```

- [ ] Valida'n la sintaxi sense aplicar canvis:

```bash
sudo nft -c -f /etc/nftables.conf
```

**Comprova sobretot:**
La cadena `forward` permet el trànsit de `enp2s0` cap a `enp1s0`.
El trànsit de retorn `established,related` està permès.
La regla `masquerade` utilitza la interfície WAN real.
La xarxa d'origen de la regla NAT és la LAN correcta.
El fitxer persistent coincideix amb les regles carregades.

**Atenció:** `flush ruleset` elimina totes les regles nftables carregades abans d'aplicar aquest fitxer. Utilitza aquest exemple només si el servidor està dedicat a aquesta pràctica i has comprovat que no hi ha altres regles que calgui conservar.

Una política `input accept` és permissiva. És només una simplificació de l'entorn de pràctiques i no substitueix una política de tallafoc adequada.

## A9. Kea DHCP

**Fitxer de configuració del servidor Debian:** `/etc/kea/kea-dhcp4.conf`.

- [ ] Comprova el servei:

```bash
sudo systemctl status kea-dhcp4-server --no-pager
```

- [ ] Comprova quin fitxer de configuració utilitza el servei:

```bash
systemctl cat kea-dhcp4-server
```

- [ ] Consulta el fitxer habitual:

```bash
sudo cat /etc/kea/kea-dhcp4.conf
```

**Revisa amb deteniment:**
La interfície de xarxa on Kea escolta: ha de ser la LAN (`enp2s0`).
La subxarxa configurada: `172.16.X.0/24`.
El rang d'adreces assignables.
La passarel·la: `172.16.X.1`.
El DNS anunciat als clients.
El domini de cerca: `2smx.local`.

El rang DHCP no ha d'assignar les adreces reservades dels servidors (`172.16.X.1` i `172.16.X.2`).

Exemple orientatiu de les opcions DHCP dins de la configuració del servidor Debian:

```json
"option-data": [
    {
        "name": "routers",
        "data": "172.16.X.1"
    },
    {
        "name": "domain-name-servers",
        "data": "172.16.X.2, 172.16.X.1"
    },
    {
        "name": "domain-name",
        "data": "2smx.local"
    }
]
```

En aquesta fase, Windows (`172.16.X.2`) és DNS primari i Debian (`172.16.X.1`) és DNS secundari. Kea anuncia tots dos, però no tots els clients interpreten la llista com una prioritat estricta: la selecció, l'alternança o l'ús del servidor secundari depèn del sistema operatiu i del seu resolvedor.

- [ ] Valida la configuració amb l'eina disponible:

```bash
sudo kea-dhcp4 -t /etc/kea/kea-dhcp4.conf
```

Si aquesta opció no està disponible en la versió instal·lada, consulta les opcions de `kea-dhcp4` i els registres del servei. No reiniciïs Kea fins que la configuració sigui vàlida.

- [ ] Consulta els registres:

```bash
sudo journalctl -u kea-dhcp4-server -n 50 --no-pager
```

- [ ] Comprova la configuració del backend d'arrendaments:

```bash
sudo grep -nE 'lease-database|name|persist' /etc/kea/kea-dhcp4.conf
```

La ubicació i el backend dels arrendaments depenen de la configuració real. No donis per fet que existeix un fitxer concret.

## A10. BIND9: zones secundàries

**Fitxer de configuració del servidor Debian:** `/etc/bind/named.conf.local`.

- [ ] Consulta la configuració de zones:

```bash
sudo cat /etc/bind/named.conf.local
```

Configuració de referència per a aquest laboratori:

```bind
zone "2smx.local" {
    type secondary;
    file "/var/cache/bind/db.2smx.local";
    primaries { 172.16.X.2; };
};

zone "X.16.172.in-addr.arpa" {
    type secondary;
    file "/var/cache/bind/db.172.16.X";
    primaries { 172.16.X.2; };
};
```

**Atenció amb la zona inversa:** per a una xarxa `172.16.X.0/24`, el nom de zona inversa és `X.16.172.in-addr.arpa`. Per exemple, si `X=0`, és `0.16.172.in-addr.arpa`.

- [ ] Comprova:
- `type secondary` a les dues zones. 
- `primaries` apunta a Windows (`172.16.X.2`). 
- Els noms de zona coincideixen exactament amb els de Windows. 
- Els fitxers secundaris són a `/var/cache/bind/`. 
- No hi ha definicions duplicades o antigues de les mateixes zones. 

- [ ] Valida la configuració:

```bash
sudo named-checkconf
```

- [ ] Consulta l'estat de les zones:

```bash
sudo rndc zonestatus 2smx.local
sudo rndc zonestatus X.16.172.in-addr.arpa
```

Substitueix `X` pel valor assignat.

- [ ] Comprova els fitxers de zona transferits:

```bash
sudo ls -lah /var/cache/bind/
```

**Fitxers de zona secundària del servidor Debian:** `/var/cache/bind/db.2smx.local` i `/var/cache/bind/db.172.16.X` (els noms exactes depenen de la configuració).

Els fitxers secundaris els gestiona BIND9. **No els editis manualment.** 
Les modificacions de registres s'han de fer a Windows, al servidor primari.

- [ ] Consulta els registres de BIND9:

```bash
sudo journalctl -u bind9 -n 100 --no-pager
```

- [ ] Comprova els números de sèrie SOA als dos servidors:

```bash
dig @172.16.X.2 2smx.local SOA +short
dig @172.16.X.1 2smx.local SOA +short
```

Els números de sèrie han de coincidir quan la transferència s'ha completat. Repeteix la mateixa comprovació per a la zona inversa:

```bash
dig @172.16.X.2 X.16.172.in-addr.arpa SOA +short
dig @172.16.X.1 X.16.172.in-addr.arpa SOA +short
```

Per forçar una nova transferència des de Debian:

```bash
sudo rndc retransfer 2smx.local
sudo rndc retransfer X.16.172.in-addr.arpa
```

No és necessari fer-ho habitualment: BIND9 actualitza les zones automàticament mitjançant notificacions i comprovacions SOA.

## A11. Comprovació global des de Debian

Les ordres següents s'executen al **servidor Debian**.

- [ ] Connectivitat amb Windows:

```bash
ping -c 4 172.16.X.2
```

- [ ] Connectivitat amb un client (substitueix la IP):

```bash
ping -c 4 172.16.X.Y
```

- [ ] Resolució directa al DNS primari:

```bash
dig @172.16.X.2 srvdhcp.2smx.local A +noall +comments +answer
```

- [ ] Resolució directa al DNS secundari:

```bash
dig @172.16.X.1 srvdhcp.2smx.local A +noall +comments +answer
```

- [ ] Resolució inversa al DNS primari:

```bash
dig @172.16.X.2 -x 172.16.X.1 +noall +comments +answer
```

- [ ] Resolució inversa al DNS secundari:

```bash
dig @172.16.X.1 -x 172.16.X.1 +noall +comments +answer
```

- [ ] Resolució externa a través de Debian:

```bash
dig @172.16.X.1 www.google.com A +noall +comments +answer
```

- [ ] Comprova l'estat del DNS i els ports:

```bash
sudo ss -lntup | grep ':53'
```

------------------------------------------------------------------------

# B. SERVIDOR WINDOWS SERVER 2022

Executa les comprovacions des d'una sessió de PowerShell oberta com a administrador quan sigui necessari. Les consultes DNS i moltes comprovacions de xarxa no necessiten privilegis elevats.

## B1. Configuració de la interfície de xarxa

- [ ] Identifica les interfícies:

```powershell
Get-NetAdapter
```

- [ ] Consulta les adreces IP:

```powershell
Get-NetIPConfiguration
Get-NetIPAddress -AddressFamily IPv4
```

La interfície LAN ha de tenir:
- IP estàtica `172.16.X.2`.
- Màscara `/24` (`255.255.255.0`).
- Sense una adreça IP duplicada.
- Passarel·la `172.16.X.1`, si el servidor necessita sortir a Internet a través de Debian.

- [ ] Consulta les rutes:

```powershell
Get-NetRoute -AddressFamily IPv4
```

Comprova que la ruta de la xarxa local és correcta i que la ruta per defecte, si està configurada, apunta a `172.16.X.1`.

## B2. Configuració DNS de la interfície Windows

- [ ] Consulta els DNS configurats a la interfície:

```powershell
Get-DnsClientServerAddress -AddressFamily IPv4
```

En aquest escenari, Windows és el servidor DNS primari de la zona local. És habitual que utilitzi la seva pròpia IP (`172.16.X.2`) com a DNS. 
No configuris Debian com a únic DNS de la interfície del servidor Windows: Windows ha de poder consultar el seu propi servei DNS.

Si es vol comprovar la resolució abans que el servei DNS estigui operatiu, es pot consultar explícitament un altre servidor amb `Resolve-DnsName` i el paràmetre `-Server`.

## B3. Fitxer `hosts` de Windows

**Fitxer del servidor Windows:** `C:\Windows\System32\drivers\etc\hosts`.

- [ ] Obre el fitxer:

```powershell
notepad C:\Windows\System32\drivers\etc\hosts
```

Comprova que no hi ha entrades antigues o contradictòries. El fitxer `hosts` no crea registres a les zones DNS i pot fer que les proves locals donin resultats diferents dels que proporciona el servidor DNS.

## B4. Comprovar el rol DNS i el servei

- [ ] Comprova que el rol DNS està instal·lat:

```powershell
Get-WindowsFeature -Name DNS
```

Ha d'aparèixer `Installed`.

- [ ] Comprova el servei:

```powershell
Get-Service -Name DNS
```

L'estat esperat és `Running`.

- [ ] Comprova que el servidor escolta al port DNS:

```powershell
Get-NetUDPEndpoint -LocalPort 53
Get-NetTCPConnection -LocalPort 53 -State Listen
```

Si no apareix cap resultat, comprova primer l'estat del servei DNS i els registres d'esdeveniments.

## B5. Zones DNS primàries

- [ ] Obre l'eina gràfica:

**Administrador del servidor → Herramientas → DNS**

- [ ] Expandeix el servidor i consulta:
  - **Zonas de búsqueda directa**: ha d'existir `2smx.local`.
  - **Zonas de búsqueda inversa**: ha d'existir la zona inversa corresponent a `172.16.X.0/24`.

- [ ] Consulta les zones amb PowerShell:

```powershell
Get-DnsServerZone
```

La zona `2smx.local` ha de ser primària. La zona inversa també ha de ser primària.

- [ ] Consulta els registres de la zona directa:

```powershell
Get-DnsServerResourceRecord -ZoneName "2smx.local"
```

Comprova que hi ha els registres necessaris, per exemple:
- `srvwin` → `172.16.X.2`.
- `srvdhcp` → `172.16.X.1`.
- `srvdns` → `172.16.X.1`, si s'ha decidit utilitzar aquest àlies.
- Altres registres requerits per la pràctica.

Si `srvdhcp` i `srvdns` apunten a la mateixa IP, a la zona inversa és habitual mantenir un únic PTR per a la IP del servidor, amb el nom principal escollit.

- [ ] Consulta els registres de la zona inversa:

```powershell
Get-DnsServerResourceRecord -ZoneName "X.16.172.in-addr.arpa"
```

Substitueix `X` pel número de xarxa. Comprova que les adreces IP tenen els registres PTR esperats, inclosos els dels dos servidors.

## B6. Transferències de zona cap a Debian

Aquesta part és imprescindible perquè Debian funcioni com a DNS secundari.

- [ ] A l'eina gràfica DNS del **servidor Windows**, obre les propietats de la zona `2smx.local`.

- [ ] A la pestanya **Transferencias de zona**:
  - Activa les transferències de zona.
  - Limita-les als servidors indicats.
  - Inclou la IP del servidor Debian: `172.16.X.1`.

- [ ] A la pestanya **Notificaciones**:
  - Configura l'enviament de notificacions als servidors secundaris, si es gestiona explícitament.
  - Inclou `172.16.X.1`.

- [ ] Repeteix la configuració per a la zona inversa.

- [ ] Comprova la configuració amb PowerShell al **servidor Windows**:

```powershell
Get-DnsServerZone -Name "2smx.local" | Format-List *
Get-DnsServerZone -Name "X.16.172.in-addr.arpa" | Format-List *
```

- [ ] Comprova la connectivitat TCP cap al servidor Debian pel port 53:

```powershell
Test-NetConnection 172.16.X.1 -Port 53
```

Les transferències de zona utilitzen TCP 53. Les consultes DNS habituals utilitzen principalment UDP 53, però també poden utilitzar TCP 53.

**Important:** habilitar les transferències no és el mateix que habilitar les notificacions. Les transferències permeten que Debian obtingui la zona.
Les notificacions avisen el secundari que hi ha canvis. Si les notificacions no estan configurades, el secundari encara pot detectar canvis mitjançant les comprovacions periòdiques SOA, però pot trigar més.

## B7. Reenviadors DNS de Windows

- [ ] Consulta els reenviadors:

```powershell
Get-DnsServerForwarder
```

Si Windows ha de resoldre dominis externs, comprova que té configurats reenviadors accessibles o una altra configuració de recursió adequada. 
La passarel·la del servidor Windows ha de permetre arribar-hi a través de Debian.

- [ ] Comprova la resolució externa directament contra Windows:

```powershell
Resolve-DnsName www.google.com -Server 172.16.X.2 -Type A
```

Si les consultes locals funcionen però les externes no, revisa els reenviadors, la recursió i la connectivitat del servidor.

## B8. Tallafoc de Windows

- [ ] Comprova que el perfil de xarxa és el que correspon:

```powershell
Get-NetConnectionProfile
```

- [ ] Consulta les regles relacionades amb DNS:

```powershell
Get-NetFirewallRule | Where-Object {
    $_.DisplayGroup -like "*DNS*" -or $_.DisplayName -like "*DNS*"
}
```

El nom del grup pot variar segons l'idioma del sistema. Si la consulta no retorna regles, cerca-les pel nom o comprova-les des de **Firewall de Windows Defender con seguridad avanzada**.

Cal permetre:
- Consultes DNS entrants per UDP 53.
- Consultes DNS entrants per TCP 53.
- Transferències de zona per TCP 53 des del servidor Debian (`172.16.X.1`).

No desactivis tot el tallafoc per solucionar una incidència DNS. Identifica la regla concreta i limita'n l'abast quan sigui possible.

## B9. Comprovació global des de Windows

Les ordres següents s'executen al **servidor Windows**.

- [ ] Connectivitat amb Debian:

```powershell
ping 172.16.X.1
```

- [ ] Consultar el registre A al DNS primari:

```powershell
Resolve-DnsName srvdhcp.2smx.local -Server 172.16.X.2 -Type A
```

- [ ] Consultar el registre A al DNS secundari:

```powershell
Resolve-DnsName srvdhcp.2smx.local -Server 172.16.X.1 -Type A
```

- [ ] Consultar la resolució inversa:

```powershell
Resolve-DnsName 172.16.X.1 -Server 172.16.X.2 -Type PTR
Resolve-DnsName 172.16.X.1 -Server 172.16.X.1 -Type PTR
```

- [ ] Consultar el SOA als dos servidors:

```powershell
Resolve-DnsName 2smx.local -Server 172.16.X.2 -Type SOA
Resolve-DnsName 2smx.local -Server 172.16.X.1 -Type SOA
```

- [ ] Comprovar resolució externa:

```powershell
Resolve-DnsName www.google.com -Server 172.16.X.2 -Type A
```

------------------------------------------------------------------------

# C. CLIENTS DE LA LAN

Aquesta part permet determinar si el problema és al servidor o en la configuració que rep el client.

## C1. Comprovar la configuració IP

### Client Windows

Les ordres següents s'executen al **client Windows**.

```powershell
ipconfig /all
```

Comprova:
- Adreça IPv4 dins del rang DHCP.
- Màscara `255.255.255.0`.
- Passarel·la `172.16.X.1`.
- DNS `172.16.X.2` i `172.16.X.1`, si Kea anuncia tots dos.
- Sufix DNS `2smx.local`.

### Client Debian

Les ordres següents s'executen al **client Debian**.

```bash
ip -br address
ip route
resolvectl status
cat /etc/resolv.conf
```

La sortida concreta depèn del gestor de xarxa utilitzat pel client. `resolvectl status` només estarà disponible si el client utilitza `systemd-resolved`. Comprova que ha rebut una IP, una ruta per defecte i els DNS esperats.

## C2. Renovar la configuració DHCP

### Client Windows

Les ordres següents s'executen al **client Windows**:

```powershell
ipconfig /release
ipconfig /renew
ipconfig /all
```

### Client Debian

El procediment depèn del gestor de xarxa del client. Les ordres següents s'executen al **client Debian**.

Si utilitza NetworkManager:

```bash
nmcli device status
sudo nmcli device disconnect INTERFICIE
sudo nmcli device connect INTERFICIE
```

Substitueix `INTERFICIE` pel nom real de la interfície. Desconnectar-la pot interrompre l'accés remot al client.

Si utilitza `systemd-networkd`, comprova l'estat i renova la configuració dinàmica:

```bash
networkctl status
sudo networkctl renew INTERFICIE
```

Si utilitza un altre gestor, segueix el procediment propi d'aquest gestor. No executis ordres de renovació pròpies d'un gestor diferent del que administra realment la interfície.

## C3. Comprovar la connectivitat per etapes

### Client Debian

- [ ] El client arriba a Debian:

```bash
ping -c 4 172.16.X.1
```

- [ ] El client arriba a Windows:

```bash
ping -c 4 172.16.X.2
```

- [ ] El client arriba a una IP externa:

```bash
ping -c 4 1.1.1.1
```

- [ ] El client resol un nom extern:

```bash
nslookup www.google.com
```

### Client Windows

- [ ] El client arriba a Debian:

```powershell
ping 172.16.X.1
```

- [ ] El client arriba a Windows:

```powershell
ping 172.16.X.2
```

- [ ] El client arriba a una IP externa:

```powershell
ping 1.1.1.1
```

- [ ] El client resol un nom extern:

```powershell
nslookup www.google.com
```

Un ping fallit no demostra necessàriament que un servidor estigui caigut: el tallafoc pot bloquejar ICMP. Utilitza també les comprovacions DNS i de ports.

------------------------------------------------------------------------

# D. CONSULTES DNS: `dig`, `nslookup` I `Resolve-DnsName`

## D1. Diferència entre consulta directa i consulta inversa

- **Directa:** nom DNS : adreça IP. Normalment consulta un registre `A` (IPv4) o `AAAA` (IPv6).
- **Inversa:** adreça IP : nom DNS. Consulta un registre `PTR`.

Quan s'indica un servidor DNS a la mateixa ordre, la consulta es dirigeix explícitament a aquell servidor. Això permet comparar el primari i el secundari sense dependre del DNS que tingui configurat el client.

## D2. `dig` a Linux

Les ordres següents es poden executar al **servidor Debian** o al **client Debian** si hi ha instal·lades les eines DNS (`dnsutils`).

Sintaxi:

```bash
dig @SERVIDOR_DNS NOM TIPUS
```

Consultes de referència:

```bash
# Directa contra Windows primari
dig @172.16.X.2 srvdhcp.2smx.local A

# Directa contra Debian secundari
dig @172.16.X.1 srvdhcp.2smx.local A

# Inversa contra Windows primari
dig @172.16.X.2 -x 172.16.X.1

# Inversa contra Debian secundari
dig @172.16.X.1 -x 172.16.X.1

# SOA de la zona directa
dig @172.16.X.2 2smx.local SOA

# Servidors NS de la zona
dig @172.16.X.2 2smx.local NS

# Resolució externa a través de Debian
dig @172.16.X.1 www.google.com A
```

Sortida reduïda:

```bash
dig @172.16.X.2 srvdhcp.2smx.local A +noall +comments +answer
```

Només la resposta:

```bash
dig @172.16.X.2 srvdhcp.2smx.local A +short
```

Codis d'estat importants:
- `NOERROR`: la consulta s'ha processat sense error DNS. Pot no haver-hi cap registre del tipus sol·licitat.
- `NXDOMAIN`: el nom consultat no existeix.
- `SERVFAIL`: el servidor no ha pogut completar la resolució.
- `REFUSED`: el servidor rebutja la consulta per política d'accés.
- `TIMEOUT`: no s'ha rebut resposta dins del temps d'espera.

La bandera `aa` de la capçalera indica que la resposta és autoritativa per a la zona consultada. `NOERROR` per si sol no demostra que el registre existeixi ni que la resposta sigui autoritativa.

## D3. `nslookup` a Linux i Windows

`nslookup` està disponible tant al **client Debian** com al **client Windows**, i també es pot utilitzar als servidors.

Sintaxi:

```text
nslookup NOM SERVIDOR_DNS
```

Exemples:

```text
# Directa contra Windows
nslookup srvdhcp.2smx.local 172.16.X.2

# Directa contra Debian
nslookup srvdhcp.2smx.local 172.16.X.1

# Inversa contra Windows
nslookup 172.16.X.1 172.16.X.2

# Inversa contra Debian
nslookup 172.16.X.1 172.16.X.1
```

Consulta de tipus concret:

```text
nslookup -type=SOA 2smx.local 172.16.X.2
nslookup -type=NS 2smx.local 172.16.X.2
```

Mode interactiu:

```text
nslookup
server 172.16.X.2
srvdhcp.2smx.local
172.16.X.1
set type=SOA
2smx.local
exit
```

## D4. `Resolve-DnsName` a Windows PowerShell

Les ordres següents s'executen al **servidor Windows** o al **client Windows**.

Consultes equivalents:

```powershell
# Directa
Resolve-DnsName srvdhcp.2smx.local -Server 172.16.X.2 -Type A

# Inversa
Resolve-DnsName 172.16.X.1 -Server 172.16.X.2 -Type PTR

# SOA
Resolve-DnsName 2smx.local -Server 172.16.X.2 -Type SOA

# NS
Resolve-DnsName 2smx.local -Server 172.16.X.2 -Type NS

# Externa
Resolve-DnsName www.google.com -Server 172.16.X.2 -Type A
```

`Resolve-DnsName` és una ordre de PowerShell. No s'ha d'executar amb `sudo` a Linux. A Debian, utilitza `dig` o `nslookup`.

------------------------------------------------------------------------

# E. DIAGNOSI RÀPIDA SEGONS EL PROBLEMA

| Problema | Possibles causes | Primera comprovació |
|---|---|---|
| El client no rep IP | Kea aturat, interfície incorrecta, rang DHCP erroni o client en una xarxa diferent | `systemctl status kea-dhcp4-server` i `journalctl -u kea-dhcp4-server` al servidor Debian |
| El client té IP però no passarel·la | Opció `routers` incorrecta a Kea | `ip route` al client Debian o `ipconfig /all` al client Windows |
| El client arriba a Debian però no a Windows | IP, màscara, tallafoc o connexió LAN | `ping 172.16.X.2` i comprovació d'adreces |
| El client arriba a Debian però no surt a Internet | Forwarding, nftables, ruta WAN o NAT | `sysctl net.ipv4.ip_forward`, `ip route` i `nft list ruleset` al servidor Debian |
| Es resolen noms locals però no externs | Forwarders, recursió, connectivitat WAN o DNS de Windows | `dig @172.16.X.1 www.google.com A` i `Resolve-DnsName www.google.com -Server 172.16.X.2` |
| Windows resol però Debian no | BIND9 aturat, zona secundària no transferida o transferència bloquejada | `rndc zonestatus`, logs de BIND9 i comparació SOA al servidor Debian |
| Debian resol però Windows no | Zona o registre absent a Windows, servei DNS o tallafoc | `Get-DnsServerZone` i `Get-Service DNS` al servidor Windows |
| La resolució directa funciona però la inversa no | Zona inversa absent o registre PTR incorrecte | Consulta SOA de la zona inversa i consulta `-x` |
| Els dos DNS retornen dades diferents | Transferència pendent, serial no incrementat, notificacions o transferència fallida | Comparar SOA als dos servidors |
| `SERVFAIL` | Error de zona, recursió, reenviador o transferència | Logs del DNS i consulta SOA |
| `NXDOMAIN` | El nom no existeix a la zona consultada o està mal escrit | Comprovar el registre a la zona directa |
| `REFUSED` | ACL o política de consultes/transferències | `allow-query`, `allow-recursion` i configuració de transferències a BIND9 |
| `TIMEOUT` | Servei aturat, IP incorrecta, tallafoc o port bloquejat | Estat del servei, `ss` a Debian i `Test-NetConnection` a Windows |

## E1. Interpretar correctament els errors

No tots els resultats diferents d'una adreça IP indiquen que el servidor DNS estigui avariat.

- `NXDOMAIN` és una resposta vàlida quan el nom no existeix.
- `NOERROR` sense resposta pot indicar que el nom existeix però no té el tipus de registre sol·licitat (NODATA).
- `SERVFAIL` indica que el servidor no ha pogut completar la consulta.
- `REFUSED` indica que el servidor ha rebutjat la consulta.
- `TIMEOUT` sol apuntar a un problema de connectivitat, servei o tallafoc, però cal confirmar-ho.

------------------------------------------------------------------------

# F. ABANS DE MODIFICAR UNA CONFIGURACIÓ

Segueix aquestes normes per evitar empitjorar una incidència:

- [ ] Identifica quin equip presenta el problema: Debian, Windows o client.
- [ ] Anota l'adreça IP, la màscara, la passarel·la i els DNS actuals.
- [ ] Fes una còpia del fitxer abans de modificar-lo.

Exemple al **servidor Debian**:

```bash
sudo cp /etc/bind/named.conf.local /etc/bind/named.conf.local.bak
```

- [ ] Modifica un únic component cada vegada.
- [ ] Valida la sintaxi abans de reiniciar o recarregar el servei.

Exemples al **servidor Debian**:

```bash
sudo named-checkconf
sudo nft -c -f /etc/nftables.conf
```

- [ ] Després d'un canvi, comprova el servei i els registres al **servidor Debian**:

```bash
sudo systemctl status bind9 --no-pager
sudo journalctl -u bind9 -n 50 --no-pager
```

- [ ] Al **servidor Windows**, comprova el servei i els esdeveniments abans de canviar altres opcions:

```powershell
Get-Service DNS
Get-WinEvent -LogName "DNS Server" -MaxEvents 30
```

- [ ] No desactivis completament el tallafoc per provar si el DNS funciona.
- [ ] No editis manualment els fitxers de zones secundàries de BIND9 al servidor Debian.
- [ ] No canviïs simultàniament la configuració IP, el DHCP, el DNS i el tallafoc. Si alguna cosa deixa de funcionar, no sabràs quin canvi n'és la causa.
- [ ] Després de cada canvi, repeteix la comprovació que inicialment fallava.

------------------------------------------------------------------------

# G. FULL DE RESULTATS DE LA DIAGNOSI

Completa aquesta llista abans de demanar ajuda. Permet identificar ràpidament en quin punt deixa de funcionar la infraestructura.

- [ ] Debian té la IP LAN correcta. Resultat / observacions:
- [ ] Windows té la IP correcta. Resultat / observacions:
- [ ] Debian i Windows es comuniquen. Resultat / observacions:
- [ ] Debian té ruta per defecte WAN. Resultat / observacions:
- [ ] IPv4 forwarding està activat. Resultat / observacions:
- [ ] nftables aplica les regles esperades. Resultat / observacions:
- [ ] Kea DHCP està actiu. Resultat / observacions:
- [ ] El client rep IP i passarel·la. Resultat / observacions:
- [ ] El client rep els DNS correctes. Resultat / observacions:
- [ ] El rol DNS de Windows està actiu. Resultat / observacions:
- [ ] Windows resol la zona directa. Resultat / observacions:
- [ ] Windows resol la zona inversa. Resultat / observacions:
- [ ] BIND9 està actiu a Debian. Resultat / observacions:
- [ ] Debian té les dues zones com a secundàries. Resultat / observacions:
- [ ] El SOA coincideix entre primari i secundari. Resultat / observacions:
- [ ] Debian resol noms locals. Resultat / observacions:
- [ ] Debian resol dominis externs. Resultat / observacions:
- [ ] El client resol noms locals. Resultat / observacions:
- [ ] El client resol dominis externs. Resultat / observacions:

## Informació que cal aportar quan es demana ajuda

Si no aconsegueixes resoldre la incidència, facilita:

Quin equip falla: Debian, Windows o client.
Quina comprovació estaves fent i quina ordre has executat.
La sortida completa de l'ordre, incloent-hi els missatges d'error.
Les adreces IP, màscara, passarel·la i DNS de l'equip afectat.
Els canvis que has fet immediatament abans que aparegués el problema.

**No enviïs només una captura on es vegi que alguna cosa no funciona.** La sortida de les ordres i els fitxers de configuració permeten identificar molt millor l'origen de l'error.

------------------------------------------------------------------------

**Fi de la Guia RA2 DNS --- 2n SMX · Debian 13 / Windows Server 2022**
