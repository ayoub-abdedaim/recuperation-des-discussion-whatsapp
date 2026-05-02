import xml.etree.ElementTree as ET
import subprocess
import re
import time
import os

ADB = r"C:\Users\Ayoub\AppData\Local\Android\Sdk\platform-tools\adb.exe"
if not os.path.exists(ADB):
    ADB = "adb"  # Fallback si le chemin n'existe pas

processed = set()

# 🔧 exécution ADB sécurisée
def adb(cmd):
    try:
        subprocess.run(
            [ADB] + cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15
        )
    except Exception as e:
        print(f"⚠ adb command failed: {' '.join(cmd)}")

# 🔧 dump UI sécurisé
def dump_ui():
    try:
        # Essayer de dumper l'UI avec un système de retry
        for _ in range(2):
            adb(["shell", "uiautomator", "dump", "/sdcard/ui.xml"])
            time.sleep(1)
            adb(["pull", "/sdcard/ui.xml"])
            if os.path.exists("ui.xml"):
                return True
            time.sleep(1)
    except Exception as e:
        print("⚠ dump_ui failed:", e)
    return False

def find_nodes():
    if not os.path.exists("ui.xml"):
        return []
    try:
        tree = ET.parse("ui.xml")
        root = tree.getroot()
        return list(root.iter("node"))
    except:
        return []

def click_bounds(bounds):
    coords = list(map(int, re.findall(r"\d+", bounds)))
    if len(coords) == 4:
        x = (coords[0] + coords[2]) // 2
        y = (coords[1] + coords[3]) // 2
        adb(["shell", "input", "tap", str(x), str(y)])

def click_node(node):
    if "bounds" in node.attrib:
        click_bounds(node.attrib["bounds"])

def click_text(text_target, exact=False):
    for node in find_nodes():
        text = node.attrib.get("text", "")
        desc = node.attrib.get("content-desc", "")
        
        # Vérifier le texte
        if text:
            if exact and text.lower() == text_target.lower():
                click_node(node)
                print("✔ Click (texte exact):", text)
                return True
            elif not exact and text_target.lower() in text.lower():
                click_node(node)
                print("✔ Click (texte partiel):", text)
                return True
                
        # Vérifier la description (content-desc)
        if desc:
            if exact and desc.lower() == text_target.lower():
                click_node(node)
                print("✔ Click (desc exacte):", desc)
                return True
            elif not exact and text_target.lower() in desc.lower():
                click_node(node)
                print("✔ Click (desc partielle):", desc)
                return True
    return False

# 🔧 récupérer chats visibles (filtrés de façon optimale)
def get_visible_chats():
    chats = []
    
    # Méthode 1: Trouver les chats par ID de ressource (très fiable sur WhatsApp)
    for node in find_nodes():
        res_id = node.attrib.get("resource-id", "")
        text = node.attrib.get("text", "")
        if "conversations_row_contact_name" in res_id and text:
            chats.append((text, node.attrib["bounds"]))
            
    # Méthode 2: Si la méthode 1 ne trouve rien, on utilise un heuristique amélioré
    if not chats:
        blacklist = [
            "rechercher", "whatsapp", "discussions", "actus", "appels", 
            "outils", "communautés", "nouveau message", "plus d'options"
        ]
        for node in find_nodes():
            text = node.attrib.get("text", "")
            if (
                text
                and len(text) < 30
                and text.lower() not in blacklist
                and not text.isdigit()
                # Ignorer les dates (ex: 08/12/2025 ou 25/04/2026)
                and not re.match(r"^\d{2}/\d{2}/\d{4}$", text)
                # Ignorer les heures (ex: 14:30)
                and not re.match(r"^\d{2}:\d{2}$", text)
                # Ignorer les types de médias ou mots isolés des messages
                and text.lower() not in ["hier", "vidéo", "photo", "audio", "appel vocal", "appel vidéo", "autocollant", "document", "gif"]
            ):
                chats.append((text, node.attrib["bounds"]))

    return chats

def open_chat_menu():
    # Tenter de trouver le bouton menu par sa description (Plus d'options)
    for node in find_nodes():
        desc = node.attrib.get("content-desc", "")
        if desc and ("plus d'options" in desc.lower() or "more options" in desc.lower()):
            click_node(node)
            return True
            
    # Si introuvable, cliquer sur les coordonnées par défaut (en haut à droite)
    adb(["shell", "input", "tap", "680", "150"])
    return True

# 🚀 LANCER WHATSAPP (stable)
print("🚀 Lancement de WhatsApp Business...")
adb(["shell", "monkey", "-p", "com.whatsapp.w4b", "-c", "android.intent.category.LAUNCHER", "1"])
time.sleep(5)

loops = 8

for i in range(loops):
    print(f"\n🔄 LOOP {i+1}")

    try:
        dump_ui()
        chats = get_visible_chats()
        
        # Supprimer les doublons tout en gardant l'ordre
        unique_chats = []
        seen = set()
        for name, bounds in chats:
            if name not in seen:
                seen.add(name)
                unique_chats.append((name, bounds))

        for name, bounds in unique_chats:
            if name in processed:
                continue

            print("\n📌 Processing:", name)
            processed.add(name)

            # 1. Ouvrir le chat
            click_bounds(bounds)
            time.sleep(2)

            # 2. Ouvrir le menu ⋮
            dump_ui()
            open_chat_menu()
            time.sleep(1.5)

            # 3. Cliquer sur "Plus"
            dump_ui()
            # Utiliser exact=True pour ne pas cliquer sur "Voir plus" dans les messages (comme Facebook)
            if not click_text("Plus", exact=True):
                print("❌ Plus non trouvé (recherche exacte), tentative partielle...")
                if not click_text("Plus"):
                    print("❌ Plus non trouvé")
                    adb(["shell", "input", "keyevent", "4"]) # Retour liste
                    continue
            
            time.sleep(1.5)

            # 4. Cliquer sur "Exporter discussion"
            dump_ui()
            if not click_text("Exporter discussion", exact=True):
                if not click_text("Exporter"):
                    print("❌ Export non trouvé")
                    adb(["shell", "input", "keyevent", "4"]) # Fermer menu
                    time.sleep(0.5)
                    adb(["shell", "input", "keyevent", "4"]) # Retour liste
                    continue

            time.sleep(2)

            # 5. Cliquer sur "Sans médias"
            dump_ui()
            if not click_text("Sans médias", exact=True):
                if not click_text("Sans"):
                    print("❌ Sans média non trouvé")
                    adb(["shell", "input", "keyevent", "4"]) # Annuler export
                    time.sleep(0.5)
                    adb(["shell", "input", "keyevent", "4"]) # Retour liste
                    continue

            time.sleep(3)

            # 6. Cliquer sur "Drive"
            dump_ui()
            if not click_text("Drive", exact=True) and not click_text("Drive"):
                print("❌ Drive non trouvé, essai par coordonnées")
                adb(["shell", "input", "tap", "250", "1350"])

            time.sleep(4)

            # 7. Importer dans Drive / Enregistrer
            dump_ui()
            if not click_text("Enregistrer", exact=True) and not click_text("Importer", exact=True) and not click_text("Importer"):
                print("❌ Importer non trouvé, essai par coordonnées")
                adb(["shell", "input", "tap", "650", "200"])

            print("⬆ Uploading...")
            time.sleep(7)

            # 8. Retour à la liste principale
            print("🔙 Retour à la liste")
            adb(["shell", "input", "keyevent", "4"])
            time.sleep(1)
            
            # Vérifier si on est bien de retour sur l'écran principal
            dump_ui()
            in_main = False
            for node in find_nodes():
                text = node.attrib.get("text", "")
                desc = node.attrib.get("content-desc", "")
                if text in ["Discussions", "WhatsApp"] or "Nouvelle discussion" in desc:
                    in_main = True
                    break
            
            if not in_main:
                adb(["shell", "input", "keyevent", "4"])
                time.sleep(1)

        # 🔄 scroll
        print("🔄 Scroll de la liste...")
        adb(["shell", "input", "swipe", "360", "1400", "360", "500"])
        time.sleep(3)

    except Exception as e:
        print("⚠ erreur loop:", e)
        continue

print("\n✅ FIN COMPLET")