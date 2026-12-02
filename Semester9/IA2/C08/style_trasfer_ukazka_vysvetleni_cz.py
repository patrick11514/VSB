# kompletní tutorial, ze kterého následující kód vychází: https://pytorch.org/tutorials/advanced/neural_style_tutorial.html

"""
Neural Style Transfer – Gatys et al. (2015)

------- Gramova matice -------
Gramova matice "Mapa vztahů mezi filtry":
- Gramova matice říká: 'V tomto obraze spolu silně korelují kanál 34 kanál 56.
- Jeden filtr v CNN (např. "filtr č. 34") se naučí aktivovat, když vidí nějakou konkrétní vizuální vlastnost (např. svislou čáru nebo modrou skvrnu).
- Jiný filtr (např. "filtr č. 56") se naučí aktivovat na jinou vlastnost (např. hrubou texturu nebo spirálu).
- Gramova matice pak spočítá, jak často se tyto dva filtry aktivují současně (společně) kdekoliv na obrázku.
- "kdykoliv použiješ žlutou, musíš ji nakreslit točitě"
- Style Transfer pak nutí novou fotku, aby tato pravidla dodržovala.
------- Gramova matice -------

Základní princip:
- Použijeme předtrénovanou CNN (typicky VGG-19) jen jako pevný extraktor příznaků.
- Z různých vrstev CNN bereme feature mapy pro tři obrazy:
    - content obrázek  (p)
    - style obrázek    (a)
    - generovaný obraz (x), který optimalizujeme
- Definujeme dvě složky ztráty:
    - content loss  = podobnost feature map mezi x a p v jedné / několika vrstvách
    - style loss    = podobnost „stylu“ (Gramovy matice) mezi x a a v několika vrstvách
- Celková ztráta je kombinací obou:
    L(x) = α * L_content(x, p) + β * L_style(x, a)


Jak to souvisí se schématem z článku (tři „věže“ – styl / optimalizace / obsah):

- Levá věž – STYL 
    - Stylový obrázek a proženeme přes VGG.
    - Ve vybraných vrstvách spočítáme Gramovy matice pro styl (A^L),
      které popisují korelace mezi kanály (textury, štětec, barvy).
    - Také se spočítají Gramovy matice pro generovaný obrázek x  (G^L)
    - Pro každou vrstvu existují tedy dvě Gramovy matice: jedna pro styl, jedna pro generovaný obrázek 
    - Style loss je MSE mezi těmito matice přes různé vrstvy
    
- Pravá věž – OBSAH:
    - Content obrázek p proženeme přes VGG.
    - V jedné vybrané vrstvě (typicky „conv4_2“) bereme feature mapy:
        F^l = feature mapy generovaného obrázku x,
        P^l = feature mapy content obrázku p.
    - Content loss je MSE mezi těmito feature mapami.

- Prostřední věž – GENEROVANÝ OBRAZ A GRADIENT DESCENT:
    - Začínáme z náhodného šumu nebo z kopie content obrázku – to je náš x.
    - Stejný VGG model používáme i pro x, z jeho vrstev čteme F^l a G^L.
    - V každé iteraci spočítáme celkovou ztrátu:
        L_total = α * L_content + β * L_style.
    - Potom spočítáme gradient a aktualizujeme pixely x

"""

# Níže je content loss.

import torch.nn as nn
import torch.nn.functional as F


class ContentLoss(nn.Module):
    """
    Content loss pro jednu konkrétní vrstvu modelu.

    Myšlenka:
    - Vezmeme feature mapu content obrázku (target_feature) z vybrané vrstvy CNN.
    - V každém forward průchodu porovnáváme feature mapu optimalizovaného
      obrázku (input) s touto target_feature pomocí MSE.
    - Čím menší MSE, tím více zachováváme obsah původního obrázku v dané vrstvě.
    """

    def __init__(self, target_feature):
        # target_feature: výstup vybrané vrstvy pro content obrázek
        super().__init__()

        # detach() = odříznutí výpočtového grafu
        # Nechceme počítat gradienty vůči target_feature,
        # protože content obrázek je konstantní „vzorek“, nikoli parametr k učení.
        self.target = target_feature.detach()

        # Sem si budeme ukládat aktuální hodnotu ztráty
        # po každém forward průchodu.
        self.loss = None

    def forward(self, input):
        """
        input: feature mapa ze stejné vrstvy, ale pro právě optimalizovaný obrázek x.

        Vypočítáme MSE mezi input a target (content obrázkem).
        Výstupem forwardu je ale samotný input beze změny, aby bylo možné
        tento modul zařadit doprostřed modelu bez ovlivnění průchodu dat.
        """

        # Content ztráta: L_content = MSE(F_l(x), F_l(p))
        self.loss = F.mse_loss(input, self.target)

        # Vracíme input beze změny – modul se z pohledu dat
        # chová jako „identity layer“, jen navíc počítá ztrátu.
        return input


# Zde začíná část pro style loss.

def gram_matrix(input):
    """
    Gramova matice pro jednu feature mapu (resp. batch s jedním obrázkem).

    Teorie (Gatys):
    - Styl v jedné vrstvě l reprezentujeme jako korelace mezi kanály feature map.
    - Nechť F_l má tvar (C_l, H_l, W_l). Přepíšeme jej na matici tvaru (C_l, N_l),
      kde N_l = H_l * W_l (každý řádek je jeden kanál zploštěný do vektoru).
    - Gramova matice G_l = F_l * F_l^T má tvar (C_l, C_l) a popisuje vzájemné
      „podobnosti“ (korelace) jednotlivých kanálů.
    """

    # input očekáváme ve tvaru (batch_size, C, H, W)
    a, b, c, d = input.size()

    # (a * b, c * d) ~ (C, H*W) pro batch_size = 1
    # Tady zplošťujeme prostorové rozměry a dáváme je za sebou.
    features = input.view(a * b, c * d)

    # Gramova matice = F * F^T
    G = features @ features.t()

    # Normalizace podle počtu prvků:
    # Bez ní by vrstvy s větším H*W dávaly mnohem větší hodnoty
    # a neúměrně by dominovaly stylové ztrátě.
    return G.div(a * b * c * d)


class StyleLoss(nn.Module):
    """
    Style loss pro jednu konkrétní vrstvu modelu.

    Myšlenka:
    - Nejprve si pro style obrázek spočítáme Gramovu matici z dané vrstvy (target).
    - V každém forward průchodu spočítáme Gramovu matici pro aktuální obrázek x
      ve stejné vrstvě.
    - Stylová ztráta je MSE mezi Gramovými maticemi (G_l(x) a G_l(a)).
    """

    def __init__(self, target_feature):
        # target_feature: výstup vybrané vrstvy pro style obrázek
        super().__init__()

        # Uložíme si „stylovou signaturu“ vrstvy:
        # Gramova matice pro style obrázek, opět odřízneme graf pomocí detach().
        self.target = gram_matrix(target_feature).detach()

        # Stejně jako u ContentLoss si budeme
        # po každém forwardu ukládat hodnotu ztráty.
        self.loss = None

    def forward(self, input):
        """
        input: feature mapa ze stejné vrstvy, ale pro právě optimalizovaný obrázek x.

        Postup:
        - spočítáme Gramovu matici G_l(x) pro aktuální obrázek,
        - porovnáme ji s target Gram maticí G_l(a) pomocí MSE,
        - uložíme si hodnotu ztráty do self.loss.
        """

        G = gram_matrix(input)

        # Stylová ztráta: E_l = MSE(G_l(x), G_l(a))
        self.loss = F.mse_loss(G, self.target)

        # Datově je to opět „identity layer“ – vstup vracíme beze změny,
        # síť tedy může plynule pokračovat dál.
        return input


# přistoupíme k využité modelu VGG19

import torch
import torchvision.models as models


class Normalization(nn.Module):
    """
    Normalizační vrstva na začátek modelu.

    Proč:
    - Předtrénovaná VGG-19 očekává, že vstupní obrázky už jsou normalizované
      pomocí mean a std z ImageNetu.
    - Když to zabalíme do nn.Module, můžeme ji snadno vložit na začátek
      nn.Sequential modelu hned před jednotlivé konvoluční vrstvy.
    """

    def __init__(self, mean, std):
        super().__init__()

        # mean, std: tensory tvaru (3,), potřebujeme je přetvarovat na (C, 1, 1),
        # aby broadcasting fungoval pro vstupní tenzor (B, C, H, W).
        self.mean = mean.view(-1, 1, 1)
        self.std  = std.view(-1, 1, 1)

    def forward(self, img):
        # Normalizujeme po kanálech: (img - mean) / std
        return (img - self.mean) / self.std

# Výběr vrstev z VGG a konstrukce modelu

# Teď potřebujeme funkci, která:​
# - vezme předtrénovanou cnn = models.vgg19(...).features,
# - projde její vrstvy, pojmenuje je (conv_1, relu_1, pool_1, …),
# - tam, kde je potřeba, vloží ContentLoss a StyleLoss,
# - vrátí nový nn.Sequential model + seznamy loss modulů.

# Které vrstvy použít pro obsah a styl
content_layers = ['conv_4']  # např. vrstva odpovídající conv4_2
style_layers   = ['conv_1', 'conv_2', 'conv_3', 'conv_4', 'conv_5']
#style_layers = ['conv_1', 'conv_3', 'conv_5', 'conv_9', 'conv_13']

def get_style_model_and_losses(cnn, normalization_mean, normalization_std,
                               style_img, content_img):
    """
    Vytvoří nový model založený na VGG-19 a vloží do něj ContentLoss a StyleLoss moduly.

    Vstupy:
    - cnn: předtrénovaná VGG-19 (cnn.features)
    - normalization_mean, normalization_std: tensory pro Normalization vrstvu
    - style_img, content_img: už předzpracované obrázky (Tensor)

    Výstupy:
    - model: nn.Sequential obsahující:
        Normalization -> vrstvy VGG -> ContentLoss/StyleLoss moduly
      (oříznuté za poslední loss vrstvou)
    - style_losses: seznam všech StyleLoss modulů (pro pozdější sečtení ztráty)
    - content_losses: seznam všech ContentLoss modulů
    """

    # Normalizační vrstvu dáme na začátek nn.Sequential modelu
    normalization = Normalization(normalization_mean, normalization_std)

    content_losses = []
    style_losses   = []

    # Začneme modelem, který obsahuje jen Normalization
    model = nn.Sequential(normalization)

    i = 0  # počítadlo konvolučních vrstev (kvůli názvům conv_1, conv_2, ...)

    for layer in cnn.children():
        if isinstance(layer, nn.Conv2d):
            i += 1
            name = f'conv_{i}'
        elif isinstance(layer, nn.ReLU):
            name = f'relu_{i}'
            layer = nn.ReLU(inplace=False)
        elif isinstance(layer, nn.MaxPool2d):
            name = f'pool_{i}'
        elif isinstance(layer, nn.BatchNorm2d):
            name = f'bn_{i}'
        else:
            name = f'layer_{i}'

        # Přidáme aktuální vrstvu do našeho sekvenčního modelu
        model.add_module(name, layer)

        # Pokud je to vrstva zvolená pro obsah, vložíme za ni ContentLoss
        if name in content_layers:
            target = model(content_img).detach()
            content_loss = ContentLoss(target)
            model.add_module(f"content_loss_{i}", content_loss)
            content_losses.append(content_loss)

        # Pokud je to vrstva zvolená pro styl, vložíme za ni StyleLoss
        if name in style_layers:
            target_feature = model(style_img).detach()
            style_loss = StyleLoss(target_feature)
            model.add_module(f"style_loss_{i}", style_loss)
            style_losses.append(style_loss)

    # Ořízneme model za poslední loss vrstvou, zbytek VGG už nepotřebujeme
    for j in range(len(model) - 1, -1, -1):
        if isinstance(model[j], ContentLoss) or isinstance(model[j], StyleLoss):
            model = model[:j+1]
            break

    return model, style_losses, content_losses

# „stylovací“ model je teď fakticky nový model složený z částí VGG + normalizace + loss modulů
# Jak je model modifikovaný:
# na začátku je Normalization(mean, std)
# následují vrstvy VGG (conv_i, relu_i, pool_i, případně bn_i)
# za vybranými vrstvami jsou vložené ContentLoss a StyleLoss moduly, které datově fungují jako identity, ale ukládají si ztrátu

import torch.optim as optim


def run_style_transfer(cnn, normalization_mean, normalization_std,
                       content_img, style_img, input_img,
                       num_steps=300,
                       style_weight=1000000,
                       content_weight=1):
    """
    Spustí optimalizaci style transferu.

    Vstupy:
    - cnn: předtrénovaná VGG-19 (cnn.features)
    - normalization_mean, normalization_std: tensory pro Normalization
    - content_img, style_img: vstupní obrázky (Tensor, B=1, normalizované do [0,1])
    - input_img: počáteční obraz, který budeme optimalizovat (často copy content_img)
    - num_steps: počet iterací L-BFGS
    - style_weight, content_weight: α, β ve vzorci L = α * L_content + β * L_style

    Výstup:
    - optimalizovaný obrázek input_img (Tensor), kde jsou pixely „naučené“
      tak, aby odpovídaly zadanému obsahu a stylu.
    """

    print("Building the style transfer model...")

    # Sestavíme náš model + získáme seznam loss modulů
    model, style_losses, content_losses = get_style_model_and_losses(
        cnn, normalization_mean, normalization_std,
        style_img, content_img
    )

    # pokud vyuzivame model obsahujici napr BN nebo Dropout
    #model.eval()
    #model.requires_grad_(False)

    # input_img je teď náš „učený parametr“
    # requires_grad_() = říkáme autogradu, že má počítat gradienty vůči pixelům
    optimizer = optim.LBFGS([input_img.requires_grad_()])

    print("Optimizing...")
    run = [0]

    while run[0] <= num_steps:

        def closure():

            # Udržíme obraz v rozsahu [0, 1], aby zůstal validní
            with torch.no_grad():
                input_img.clamp_(0, 1)

            # Vynulujeme staré gradienty
            optimizer.zero_grad()

            # Proženeme input skrz model – cestou se uvnitř
            # ContentLoss a StyleLoss modulů naplní jejich self.loss
            model(input_img)

            style_score = 0.0
            content_score = 0.0

            # Sečteme všechny stylové ztráty
            for sl in style_losses:
                style_score += sl.loss

            # Sečteme všechny obsahové ztráty
            for cl in content_losses:
                content_score += cl.loss

            # Váhovaná kombinace podle Gatysova vzorce
            loss = style_weight * style_score + content_weight * content_score

            # Spočítáme gradienty vůči input_img
            loss.backward()

            run[0] += 1
            if run[0] % 50 == 0:
                print(f"run {run[0]}:")
                print(f"  Style Loss : {style_score.item():4f} "
                      f"Content Loss: {content_score.item():4f}")

            # L-BFGS čeká, že closure vrátí aktuální hodnotu objektivní funkce
            return loss

        optimizer.step(closure)

    # Poslední oříznutí do [0,1] po skončení optimalizace
    with torch.no_grad():
        input_img.clamp_(0, 1)

    return input_img




import torch
from PIL import Image
import matplotlib.pyplot as plt
import torchvision.transforms as transforms
from torchvision.models import vgg19, VGG19_Weights

if __name__ == "__main__":

    # --------------------------------------------------------
    # 1) Zařízení (CPU / GPU) a velikost obrázku
    # --------------------------------------------------------

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    # Velikost výstupního obrázku:
    # - na GPU si můžeme dovolit 512 px
    # - na CPU raději menší rozlišení (128 px) kvůli rychlosti
    imsize = 512 if device.type == "cuda" else 128


    # --------------------------------------------------------
    # 2) Transformace pro načítání obrázků
    # --------------------------------------------------------

    loader = transforms.Compose([
        transforms.Resize(imsize),   # změna velikosti
        transforms.ToTensor(),       # převod na Tensor v rozsahu [0,1]
    ])

    def image_loader(image_path):
        """
        Načte obrázek z disku, změní velikost, převede na tensor a přidá batch dim.

        - image = Image.open(...): načteme obrázek přes PIL
        - loader(image): aplikujeme Resize + ToTensor
        - unsqueeze(0): přidáme „fake“ batch dim (tvar B=1, C, H, W),
          což je tvar očekávaný VGG-19.
        - .to(device, torch.float): přesun na CPU/GPU a správný typ.
        """
        image = Image.open(image_path).convert("RGB")
        image = loader(image).unsqueeze(0)
        return image.to(device, torch.float)


    # --------------------------------------------------------
    # 3) Načtení content a style obrázků
    # --------------------------------------------------------

    # Cesty k obrázkům
    style_img_path   = "picasso.jpg"
    content_img_path = "in-img.jpg"

    style_img = image_loader(style_img_path)
    content_img = image_loader(content_img_path)

    # content a style obrázek mají stejný rozměr.
    assert style_img.size() == content_img.size(), \
        "Style a Content obrázek musí mít stejnou velikost"


    # --------------------------------------------------------
    # 4) Pomocné funkce pro vizualizaci (Matplotlib)
    # --------------------------------------------------------

    # unloader převádí Tensor zpět na PIL image
    unloader = transforms.ToPILImage()
    plt.ion()

    def imshow(tensor, title=None):
        """
        Zobrazí Tensor jako obrázek pomocí Matplotlib.

        Postup:
        - tensor přeneseme na CPU a zkopírujeme (clone), abychom ho neměnili in-place
        - odstraníme "fake" batch dim přes squeeze(0)
        - převedeme zpět na PIL pomocí unloader
        - zobrazíme přes plt.imshow
        """
        image = tensor.cpu().clone()
        image = image.squeeze(0)
        image = unloader(image)

        plt.imshow(image)
        if title is not None:
            plt.title(title)
        # krátká pauza, aby se okno s obrázkem stihlo překreslit
        plt.pause(0.001)


    # Pro kontrolu můžeme zobrazit vstupní obrázky
    plt.figure()
    imshow(style_img, title="Style Image")

    plt.figure()
    imshow(content_img, title="Content Image")


    # --------------------------------------------------------
    # 5) Načtení předtrénované VGG-19 a příprava CNN
    # --------------------------------------------------------

    # Předtrénovaná VGG-19 na ImageNetu, vezmeme jen .features část
    cnn = vgg19(weights=VGG19_Weights.IMAGENET1K_V1).features.to(device).eval()


    # Statistky z ImageNetu pro normalizační vrstvu
    cnn_normalization_mean = torch.tensor([0.485, 0.456, 0.406]).to(device)
    cnn_normalization_std  = torch.tensor([0.229, 0.224, 0.225]).to(device)


    # --------------------------------------------------------
    # 6) Počáteční obraz pro optimalizaci
    # --------------------------------------------------------

    # Nejjednodušší je začít kopií content obrázku:
    input_img = content_img.clone()

    # Alternativa: začít z bílého šumu (musí mít stejný tvar)
    # input_img = torch.randn(content_img.data.size(), device=device)


    plt.figure()
    imshow(input_img, title="Input Image")


    # --------------------------------------------------------
    # 7) Spuštění style transferu a zobrazení výsledku
    # --------------------------------------------------------

    output = run_style_transfer(
        cnn,
        cnn_normalization_mean, cnn_normalization_std,
        content_img, style_img, input_img,
        num_steps=300,
        style_weight=1000000,
        content_weight=1,
    )

    plt.figure()
    imshow(output, title="Output Image")

    # vypneme interaktivní mód a necháme vykreslit všechna okna
    plt.ioff()
    plt.show()


