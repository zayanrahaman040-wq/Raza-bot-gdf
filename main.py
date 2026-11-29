import discord
from discord.ext import commands
import sqlite3
import time
import os

TOKEN = os.getenv("DISCORD_TOKEN")

if not TOKEN:
    print("❌ ERRORE: Non hai messo DISCORD_TOKEN su Railway!")
    exit()

intents = discord.Intents.default()
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)

# ===== DATABASE ORE =====
db = sqlite3.connect("ore.db")
cur = db.cursor()
cur.execute("""CREATE TABLE IF NOT EXISTS ore (
    user_id INTEGER,
    forza TEXT,
    nome_ic TEXT,
    cognome_ic TEXT,
    tag TEXT,
    secondi REAL,
    PRIMARY KEY (user_id, forza)
)""")
db.commit()

attivi = {}

def format_tempo(secondi):
    secondi = int(secondi)
    h = secondi // 3600
    m = (secondi % 3600) // 60
    s = secondi % 60
    return f"{h}h {m}m {s}s"

# ===== MODAL - FORUM =====
class ForumModal(discord.ui.Modal, title="Entra in Servizio - GDF"):
    def __init__(self, forza):
        super().__init__()
        self.forza = forza
        self.nome = discord.ui.TextInput(label="Nome IC", placeholder="Es: Marco", max_length=30)
        self.cognome = discord.ui.TextInput(label="Cognome IC", placeholder="Es: Rossi", max_length=30)
        self.tag_input = discord.ui.TextInput(label="Tag", placeholder=f"Es: {forza}-001", max_length=20)
        self.add_item(self.nome)
        self.add_item(self.cognome)
        self.add_item(self.tag_input)

    async def on_submit(self, interaction: discord.Interaction):
        view = AttivazioneView(
            forza=self.forza,
            nome=self.nome.value,
            cognome=self.cognome.value,
            tag=self.tag_input.value,
            user_id=interaction.user.id
        )
        await interaction.response.send_message(
            f"✅ **Dati registrati!**\n\n"
            f"👤 **Nome:** {self.nome.value} {self.cognome.value}\n"
            f"🏷️ **Tag:** {self.tag_input.value}\n"
            f"🛡️ **Reparto:** {self.forza}\n\n"
            f"**Vuoi attivare il servizio?**",
            view=view, ephemeral=True
        )

# ===== VIEW ATTIVAZIONE =====
class AttivazioneView(discord.ui.View):
    def __init__(self, forza, nome, cognome, tag, user_id):
        super().__init__(timeout=None)
        self.forza = forza
        self.nome = nome
        self.cognome = cognome
        self.tag = tag
        self.user_id = user_id

    @discord.ui.button(label="✅ SÌ - Attiva Servizio", style=discord.ButtonStyle.green)
    async def si(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ Non è il tuo servizio!", ephemeral=True)
            return
        if interaction.user.id in attivi:
            await interaction.response.send_message("⚠️ Sei già in servizio!", ephemeral=True)
            return
        attivi[interaction.user.id] = {
            "forza": self.forza, "nome": self.nome, "cognome": self.cognome,
            "tag": self.tag, "start": time.time(), "pausa_start": None,
            "totale_pausa": 0, "in_pausa": False
        }
        view = ServizioView(user_id=interaction.user.id)
        await interaction.response.send_message(
            f"🟢 **SERVIZIO ATTIVATO!**\n\n"
            f"👤 {self.nome} {self.cognome} | 🏷️ {self.tag}\n"
            f"🛡️ Reparto: **{self.forza}**\n"
            f"⏱️ Timer partito! Solo tu vedi questo messaggio.",
            view=view, ephemeral=True
        )

    @discord.ui.button(label="❌ NO", style=discord.ButtonStyle.red)
    async def no(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("❌ Servizio non attivato.", ephemeral=True)

# ===== VIEW SERVIZIO ATTIVO =====
class ServizioView(discord.ui.View):
    def __init__(self, user_id):
        super().__init__(timeout=None)
        self.user_id = user_id

    @discord.ui.button(label="⏸️ PAUSA", style=discord.ButtonStyle.blurple)
    async def pausa(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ Non è il tuo servizio!", ephemeral=True)
            return
        dati = attivi.get(interaction.user.id)
        if not dati or dati["in_pausa"]:
            await interaction.response.send_message("⚠️ Sei già in pausa!", ephemeral=True)
            return
        dati["in_pausa"] = True
        dati["pausa_start"] = time.time()
        view = PausaView(user_id=interaction.user.id)
        await interaction.response.send_message(
            f"⏸️ **PAUSA ATTIVATA**\n⏱️ Timer in pausa, le ore non contano ora.",
            view=view, ephemeral=True
        )

    @discord.ui.button(label="🔴 SPEGNI SERVIZIO", style=discord.ButtonStyle.red)
    async def spegni(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ Non è il tuo servizio!", ephemeral=True)
            return
        dati = attivi.pop(interaction.user.id, None)
        if not dati:
            await interaction.response.send_message("⚠️ Non sei in servizio!", ephemeral=True)
            return
        ora = time.time()
        totale = ora - dati["start"] - dati["totale_pausa"]
        if dati["in_pausa"]:
            totale -= (ora - dati["pausa_start"])
        cur.execute("SELECT secondi FROM ore WHERE user_id=? AND forza=?", (interaction.user.id, dati["forza"]))
        row = cur.fetchone()
        if row:
            cur.execute("UPDATE ore SET secondi=secondi+?, nome_ic=?, cognome_ic=?, tag=? WHERE user_id=? AND forza=?",
                        (totale, dati["nome"], dati["cognome"], dati["tag"], interaction.user.id, dati["forza"]))
        else:
            cur.execute("INSERT INTO ore VALUES (?,?,?,?,?,?)",
                        (interaction.user.id, dati["forza"], dati["nome"], dati["cognome"], dati["tag"], totale))
        db.commit()
        await interaction.response.send_message(
            f"🔴 **SERVIZIO SPENTO!**\n\n"
            f"👤 {dati['nome']} {dati['cognome']} | 🏷️ {dati['tag']}\n"
            f"🛡️ {dati['forza']}\n"
            f"⏱️ **Sessione:** {format_tempo(totale)}",
            ephemeral=True
        )

# ===== VIEW IN PAUSA =====
class PausaView(discord.ui.View):
    def __init__(self, user_id):
        super().__init__(timeout=None)
        self.user_id = user_id

    @discord.ui.button(label="▶️ RITORNA IN SERVIZIO", style=discord.ButtonStyle.green)
    async def ritorna(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ Non è il tuo servizio!", ephemeral=True)
            return
        dati = attivi.get(interaction.user.id)
        if not dati or not dati["in_pausa"]:
            await interaction.response.send_message("⚠️ Non sei in pausa!", ephemeral=True)
            return
        dati["totale_pausa"] += time.time() - dati["pausa_start"]
        dati["in_pausa"] = False
        dati["pausa_start"] = None
        view = ServizioView(user_id=interaction.user.id)
        await interaction.response.send_message(
            f"🟢 **SEI TORNATO IN SERVIZIO!**\n⏱️ Timer ripartito!",
            view=view, ephemeral=True
        )

    @discord.ui.button(label="🔴 SPEGNI SERVIZIO", style=discord.ButtonStyle.red)
    async def spegni_da_pausa(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ Non è il tuo servizio!", ephemeral=True)
            return
        dati = attivi.pop(interaction.user.id, None)
        if not dati:
            await interaction.response.send_message("⚠️ Non sei in servizio!", ephemeral=True)
            return
        ora = time.time()
        totale = ora - dati["start"] - dati["totale_pausa"]
        if dati["in_pausa"]:
            totale -= (ora - dati["pausa_start"])
        cur.execute("SELECT secondi FROM ore WHERE user_id=? AND forza=?", (interaction.user.id, dati["forza"]))
        row = cur.fetchone()
        if row:
            cur.execute("UPDATE ore SET secondi=secondi+? WHERE user_id=? AND forza=?", (totale, interaction.user.id, dati["forza"]))
        else:
            cur.execute("INSERT INTO ore VALUES (?,?,?,?,?,?)", (interaction.user.id, dati["forza"], dati["nome"], dati["cognome"], dati["tag"], totale))
        db.commit()
        await interaction.response.send_message(
            f"🔴 **SERVIZIO SPENTO DALLA PAUSA!**\n⏱️ Sessione: {format_tempo(totale)}",
            ephemeral=True
        )

# ===== PANNELLO GDF - 3 BOTTONI =====
class PannelloView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="GDF", style=discord.ButtonStyle.blurple, emoji="🟢")
    async def gdf(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ForumModal("GDF"))

    @discord.ui.button(label="GICO", style=discord.ButtonStyle.secondary, emoji="🕵️")
    async def gico(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ForumModal("GICO"))

    @discord.ui.button(label="GIS", style=discord.ButtonStyle.red, emoji="🎯")
    async def gis(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ForumModal("GIS"))

# ===== COMANDI =====
@bot.tree.command(name="setup", description="Manda il pannello servizio GDF")
async def setup(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🟢 GUARDIA DI FINANZA - ZAYANMINE",
        description="Clicca il tuo reparto per entrare in servizio!\n\n🟢 **GDF** - Guardia di Finanza\n🕵️ **GICO** - Gruppo Investigazione Criminalità Organizzata\n🎯 **GIS** - Gruppo Intervento Speciale",
        color=0x00FF00
    )
    await interaction.response.send_message(embed=embed, view=PannelloView())

@bot.tree.command(name="lista_ore", description="Vedi quante ore ha fatto ognuno")
async def lista_ore(interaction: discord.Interaction, utente: discord.Member = None):
    if utente:
        cur.execute("SELECT forza, nome_ic, cognome_ic, tag, secondi FROM ore WHERE user_id=?", (utente.id,))
        rows = cur.fetchall()
        if not rows:
            await interaction.response.send_message(f"❌ {utente.mention} non ha ancora fatto ore.", ephemeral=True)
            return
        testo = "\n".join([f"**{r[0]}** - {r[1]} {r[2]} ({r[3]}) → **{format_tempo(r[4])}**" for r in rows])
        await interaction.response.send_message(f"⏱️ **ORE DI {utente.display_name}:**\n{testo}", ephemeral=True)
    else:
        cur.execute("SELECT user_id, forza, nome_ic, cognome_ic, tag, secondi FROM ore ORDER BY secondi DESC LIMIT 20")
        rows = cur.fetchall()
        if not rows:
            await interaction.response.send_message("❌ Nessuno ha ancora fatto ore.", ephemeral=True)
            return
        testo = ""
        for i, r in enumerate(rows, 1):
            testo += f"**#{i}** <@{r[0]}> - {r[1]} {r[2]} {r[3]} ({r[4]}) → **{format_tempo(r[5])}**\n"
        await interaction.response.send_message(f"📋 **LISTA ORE SERVIZIO:**\n{testo}", ephemeral=True)

@bot.tree.command(name="ore_mie", description="Vedi le tue ore")
async def ore_mie(interaction: discord.Interaction):
    await lista_ore.callback(interaction, utente=interaction.user)

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f"✅ Bot online come {bot.user} - ZAYANMINE GDF")

bot.run(TOKEN)
