"""
DU07/dcgan.py - 64x64 RGB DCGAN Generátor a Diskriminátor (standardní i podmíněná varianta).
"""

import torch
import torch.nn as nn


def dcgan_weights_init(m):
    """Inicializace vah doporučená v článku DCGAN: N(0, 0.02) pro Conv a N(1, 0.02) pro BatchNorm."""
    classname = m.__class__.__name__
    if classname.find("Conv") != -1:
        nn.init.normal_(m.weight.data, 0.0, 0.02)
    elif classname.find("BatchNorm") != -1:
        nn.init.normal_(m.weight.data, 1.0, 0.02)
        nn.init.constant_(m.bias.data, 0)


class DCGANGenerator(nn.Module):
    """64x64 RGB DCGAN Generátor: šum z (B, nz, 1, 1) -> obrázek (B, 3, 64, 64) v intervalu [-1, 1]."""

    def __init__(self, nz=100, ngf=64, nc=3):
        super().__init__()
        self.nz = nz
        self.main = nn.Sequential(
            # Transponovaná konvoluce zvětší latentní vektor (nz, 1, 1) -> (ngf*8, 4, 4)
            nn.ConvTranspose2d(nz, ngf * 8, 4, 1, 0, bias=False),
            nn.BatchNorm2d(ngf * 8),
            nn.ReLU(True),
            # Upsampling (ngf*8, 4, 4) -> (ngf*4, 8, 8)
            nn.ConvTranspose2d(ngf * 8, ngf * 4, 4, 2, 1, bias=False),
            nn.BatchNorm2d(ngf * 4),
            nn.ReLU(True),
            # Upsampling -> (ngf*2, 16, 16)
            nn.ConvTranspose2d(ngf * 4, ngf * 2, 4, 2, 1, bias=False),
            nn.BatchNorm2d(ngf * 2),
            nn.ReLU(True),
            # Upsampling -> (ngf, 32, 32)
            nn.ConvTranspose2d(ngf * 2, ngf, 4, 2, 1, bias=False),
            nn.BatchNorm2d(ngf),
            nn.ReLU(True),
            # Výstupní vrstva -> (nc, 64, 64); Tanh mapuje pixely do [-1, 1]
            nn.ConvTranspose2d(ngf, nc, 4, 2, 1, bias=False),
            nn.Tanh(),
        )

    def forward(self, z):
        if z.ndim == 2:
            z = z.unsqueeze(-1).unsqueeze(-1)
        return self.main(z)


class DCGANDiscriminator(nn.Module):
    """64x64 RGB DCGAN Diskriminátor: obrázek (B, 3, 64, 64) -> logit reálný/falešný (B,)."""

    def __init__(self, ndf=64, nc=3):
        super().__init__()
        self.main = nn.Sequential(
            # Strided konvoluce (bez MaxPoolingu) zmenšuje rozměry a LeakyReLU zabraňuje mrtvým neuronům
            # (nc, 64, 64) -> (ndf, 32, 32)
            nn.Conv2d(nc, ndf, 4, 2, 1, bias=False),
            nn.LeakyReLU(0.2, inplace=True),
            # -> (ndf*2, 16, 16)
            nn.Conv2d(ndf, ndf * 2, 4, 2, 1, bias=False),
            nn.BatchNorm2d(ndf * 2),
            nn.LeakyReLU(0.2, inplace=True),
            # -> (ndf*4, 8, 8)
            nn.Conv2d(ndf * 2, ndf * 4, 4, 2, 1, bias=False),
            nn.BatchNorm2d(ndf * 4),
            nn.LeakyReLU(0.2, inplace=True),
            # -> (ndf*8, 4, 4)
            nn.Conv2d(ndf * 4, ndf * 8, 4, 2, 1, bias=False),
            nn.BatchNorm2d(ndf * 8),
            nn.LeakyReLU(0.2, inplace=True),
            # -> (1, 1, 1) výsledné skóre (logit pro BCEWithLogitsLoss)
            nn.Conv2d(ndf * 8, 1, 4, 1, 0, bias=False),
        )

    def forward(self, x):
        return self.main(x).view(-1)


class ConditionalDCGANGenerator(nn.Module):
    """Třídně podmíněný 64x64 DCGAN Generátor (připojí embedding třídy k šumu z)."""

    def __init__(self, nz=100, ngf=64, nc=3, num_classes=2, embed_dim=16):
        super().__init__()
        self.nz = nz
        self.label_emb = nn.Embedding(num_classes, embed_dim)
        self.net = DCGANGenerator(nz=nz + embed_dim, ngf=ngf, nc=nc)

    def forward(self, z, labels):
        if z.ndim == 4:
            z = z.view(z.size(0), -1)
        emb = self.label_emb(labels)
        inp = torch.cat([z, emb], dim=1)
        return self.net(inp)


class ConditionalDCGANDiscriminator(nn.Module):
    """Třídně podmíněný 64x64 DCGAN Diskriminátor (přidá mapu třídy jako 4. kanál obrázku)."""

    def __init__(self, ndf=64, nc=3, num_classes=2):
        super().__init__()
        self.label_emb = nn.Embedding(num_classes, 64 * 64)
        self.net = DCGANDiscriminator(ndf=ndf, nc=nc + 1)

    def forward(self, x, labels):
        lmap = self.label_emb(labels).view(x.size(0), 1, x.size(2), x.size(3))
        return self.net(torch.cat([x, lmap], dim=1))
