"""
Bot Discord - Alternance BTS GTLA
==================================
Commandes disponibles :
  !chercher   → lance la recherche sur Indeed + HelloWork
  !aide       → affiche l'aide

Variables d'environnement requises (.env) :
  DISCORD_TOKEN=votre_token_discord
  INDEED_EMAIL=votre@email.com
  INDEED_PASSWORD=votre_mot_de_passe
  HELLOWORK_EMAIL=votre@email.com
  HELLOWORK_PASSWORD=votre_mot_de_passe
"""

import os
import time
import random
import asyncio
import logging

import discord
from discord.ext import commands
from dotenv import load_dotenv
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from webdriver_manager.chrome import ChromeDriverManager

# ─── Config ───────────────────────────────────────────────────────────────────

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

KEYWORDS = [
    "alternance BTS GTLA",
    "alternance BTS gestion transports logistique",
    "alternance logistique BTS",
]

RYTHME_BLACKLIST = [
    "3 jours école", "3j école", "3 jours en école",
    "4 jours entreprise", "4j entreprise",
    "1 jour école", "1j école",
    "2 jours entreprise", "2j entreprise",
]

# ─── Helpers ──────────────────────────────────────────────────────────────────

def pause(mini=1.5, maxi=3.5):
    time.sleep(random.uniform(mini, maxi))

def rythme_acceptable(texte):
    texte_lower = texte.lower()
    for mot in RYTHME_BLACKLIST:
        if mot.lower() in texte_lower:
            return False
    return True

def creer_driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    return driver

# ─── Scraping Indeed ──────────────────────────────────────────────────────────

def scraper_indeed(keyword):
    annonces = []
    driver = creer_driver()
    wait = WebDriverWait(driver, 15)

    try:
        url = f"https://fr.indeed.com/jobs?q={keyword.replace(' ', '+')}&l=France"
        driver.get(url)
        pause()

        # Accepter cookies
        try:
            driver.find_element(By.XPATH, "//button[contains(text(),'Accepter')]").click()
            pause(1, 2)
        except NoSuchElementException:
            pass

        # Connexion Indeed
        email = os.getenv("INDEED_EMAIL", "")
        password = os.getenv("INDEED_PASSWORD", "")
        if email and password:
            try:
                driver.get("https://fr.indeed.com/account/login")
                pause()
                champ = wait.until(EC.presence_of_element_located((By.ID, "ifl-InputFormField-3")))
                champ.send_keys(email)
                driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
                pause()
                champ_mdp = wait.until(EC.presence_of_element_located((By.ID, "ifl-InputFormField-7")))
                champ_mdp.send_keys(password)
                driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
                pause(2, 4)
                driver.get(url)
                pause()
            except Exception as e:
                log.warning(f"Indeed connexion échouée : {e}")

        for page in range(3):
            try:
                cartes = wait.until(
                    EC.presence_of_all_elements_located((By.CSS_SELECTOR, "div.job_seen_beacon"))
                )
            except TimeoutException:
                break

            for carte in cartes:
                try:
                    titre = carte.find_element(By.CSS_SELECTOR, "h2.jobTitle span").text.strip()
                    entreprise = carte.find_element(By.CSS_SELECTOR, "[data-testid='company-name']").text.strip()
                    lieu = carte.find_element(By.CSS_SELECTOR, "[data-testid='text-location']").text.strip()

                    if not rythme_acceptable(titre):
                        continue

                    lien = carte.find_element(By.CSS_SELECTOR, "h2.jobTitle a")
                    job_url = "https://fr.indeed.com" + lien.get_attribute("href")
                    lien.click()
                    pause(1.5, 2.5)

                    try:
                        description = wait.until(
                            EC.presence_of_element_located((By.ID, "jobDescriptionText"))
                        ).text
                        if not rythme_acceptable(description):
                            continue
                    except TimeoutException:
                        pass

                    # Favori
                    favori = False
                    try:
                        btn = driver.find_element(
                            By.CSS_SELECTOR, "button[aria-label*='ave'], button[aria-label*='avori']"
                        )
                        driver.execute_script("arguments[0].click();", btn)
                        favori = True
                        pause(0.5, 1)
                    except NoSuchElementException:
                        pass

                    annonces.append({
                        "titre": titre,
                        "entreprise": entreprise,
                        "lieu": lieu,
                        "url": job_url,
                        "favori": favori,
                        "plateforme": "Indeed"
                    })

                except Exception as e:
                    log.debug(f"Erreur carte Indeed : {e}")
                    continue

            # Page suivante
            try:
                driver.find_element(By.CSS_SELECTOR, "a[data-testid='pagination-page-next']").click()
                pause(2, 4)
            except NoSuchElementException:
                break

    finally:
        driver.quit()

    return annonces

# ─── Scraping HelloWork ───────────────────────────────────────────────────────

def scraper_hellowork(keyword):
    annonces = []
    driver = creer_driver()
    wait = WebDriverWait(driver, 15)

    try:
        # Connexion HelloWork
        email = os.getenv("HELLOWORK_EMAIL", "")
        password = os.getenv("HELLOWORK_PASSWORD", "")
        if email and password:
            try:
                driver.get("https://www.hellowork.com/connexion")
                pause()
                champ = wait.until(EC.presence_of_element_located((By.ID, "email")))
                champ.send_keys(email)
                driver.find_element(By.ID, "password").send_keys(password)
                driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
                pause(2, 4)
            except Exception as e:
                log.warning(f"HelloWork connexion échouée : {e}")

        url = f"https://www.hellowork.com/emploi/recherche.html?k={keyword.replace(' ', '+')}&c=alternance"
        driver.get(url)
        pause()

        try:
            driver.find_element(
                By.XPATH, "//button[contains(text(),'Accepter')]"
            ).click()
            pause(1, 2)
        except NoSuchElementException:
            pass

        for page in range(3):
            try:
                cartes = wait.until(
                    EC.presence_of_all_elements_located(
                        (By.CSS_SELECTOR, "article.offer-card, li[data-id-offer]")
                    )
                )
            except TimeoutException:
                break

            for carte in cartes:
                try:
                    titre = carte.find_element(By.CSS_SELECTOR, "h2, h3, .offer-title").text.strip()
                    entreprise = ""
                    lieu = ""
                    try:
                        entreprise = carte.find_element(By.CSS_SELECTOR, ".company-name, .offer-company").text.strip()
                    except NoSuchElementException:
                        pass
                    try:
                        lieu = carte.find_element(By.CSS_SELECTOR, ".offer-location, .location").text.strip()
                    except NoSuchElementException:
                        pass

                    if not rythme_acceptable(titre):
                        continue

                    lien = carte.find_element(By.CSS_SELECTOR, "a")
                    job_url = lien.get_attribute("href")
                    if not job_url.startswith("http"):
                        job_url = "https://www.hellowork.com" + job_url

                    driver.execute_script("window.open(arguments[0]);", job_url)
                    driver.switch_to.window(driver.window_handles[-1])
                    pause(1.5, 3)

                    try:
                        description = wait.until(
                            EC.presence_of_element_located(
                                (By.CSS_SELECTOR, ".offer-description, #job-description, .job-description")
                            )
                        ).text
                        if not rythme_acceptable(description):
                            driver.close()
                            driver.switch_to.window(driver.window_handles[0])
                            continue
                    except TimeoutException:
                        pass

                    favori = False
                    try:
                        btn = wait.until(EC.element_to_be_clickable(
                            (By.CSS_SELECTOR, "button[aria-label*='favori'], .bookmark-btn, .save-offer")
                        ))
                        driver.execute_script("arguments[0].click();", btn)
                        favori = True
                        pause(0.5, 1)
                    except (TimeoutException, NoSuchElementException):
                        pass

                    driver.close()
                    driver.switch_to.window(driver.window_handles[0])

                    annonces.append({
                        "titre": titre,
                        "entreprise": entreprise,
                        "lieu": lieu,
                        "url": job_url,
                        "favori": favori,
                        "plateforme": "HelloWork"
                    })

                except Exception as e:
                    log.debug(f"Erreur carte HelloWork : {e}")
                    try:
                        if len(driver.window_handles) > 1:
                            driver.close()
                            driver.switch_to.window(driver.window_handles[0])
                    except Exception:
                        pass
                    continue

            try:
                driver.find_element(By.CSS_SELECTOR, "a[rel='next'], a.pagination-next").click()
                pause(2, 4)
            except NoSuchElementException:
                break

    finally:
        driver.quit()

    return annonces

# ─── Bot Discord ──────────────────────────────────────────────────────────────

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    log.info(f"✅ Bot connecté en tant que {bot.user}")

@bot.command(name="aide")
async def aide(ctx):
    embed = discord.Embed(
        title="🎓 Bot Alternance BTS GTLA",
        description="Je cherche automatiquement des annonces d'alternance sur Indeed et HelloWork !",
        color=0x5865F2
    )
    embed.add_field(name="!chercher", value="Lance la recherche et met les annonces en favoris", inline=False)
    embed.add_field(name="Filtres actifs", value="✅ BTS GTLA\n✅ Rythme 2j école / 3j entreprise (ou non précisé)", inline=False)
    await ctx.send(embed=embed)

@bot.command(name="chercher")
async def chercher(ctx):
    msg = await ctx.send("🔍 Recherche en cours sur **Indeed** et **HelloWork**... (peut prendre 2-3 minutes)")

    toutes_annonces = []

    try:
        # Lancer le scraping dans un thread séparé pour ne pas bloquer Discord
        loop = asyncio.get_event_loop()

        await msg.edit(content="🔍 Scraping **Indeed**...")
        for keyword in KEYWORDS[:2]:
            annonces = await loop.run_in_executor(None, scraper_indeed, keyword)
            toutes_annonces.extend(annonces)

        await msg.edit(content="🔍 Scraping **HelloWork**...")
        for keyword in KEYWORDS:
            annonces = await loop.run_in_executor(None, scraper_hellowork, keyword)
            toutes_annonces.extend(annonces)

        # Dédoublonner par titre + entreprise
        vus = set()
        uniques = []
        for a in toutes_annonces:
            cle = (a["titre"].lower(), a["entreprise"].lower())
            if cle not in vus:
                vus.add(cle)
                uniques.append(a)

        favoris = [a for a in uniques if a["favori"]]
        autres = [a for a in uniques if not a["favori"]]

        await msg.edit(content=f"✅ Recherche terminée ! **{len(uniques)}** annonces trouvées, **{len(favoris)}** mises en favoris.")

        # Envoyer les résultats par embed (max 10 par message)
        if not uniques:
            await ctx.send("😕 Aucune annonce trouvée correspondant à vos critères.")
            return

        for i in range(0, min(len(uniques), 20), 5):
            batch = uniques[i:i+5]
            embed = discord.Embed(
                title=f"📋 Annonces {i+1} à {i+len(batch)}",
                color=0x00b300
            )
            for a in batch:
                statut = "⭐ Mis en favori" if a["favori"] else "➡️ Trouvé"
                embed.add_field(
                    name=f"{statut} | {a['plateforme']}",
                    value=f"**{a['titre']}**\n{a['entreprise']} — {a['lieu']}\n[Voir l'annonce]({a['url']})",
                    inline=False
                )
            await ctx.send(embed=embed)

    except Exception as e:
        log.error(f"Erreur lors de la recherche : {e}", exc_info=True)
        await ctx.send(f"❌ Une erreur s'est produite : `{e}`")

# ─── Lancement ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise ValueError("DISCORD_TOKEN manquant dans le fichier .env !")
    bot.run(token)
