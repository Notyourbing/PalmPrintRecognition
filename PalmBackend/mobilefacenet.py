# mobilefacenet.py
import torch
import torch.nn as nn
import math

def conv_bn(inp, oup, stride=1):
    return nn.Sequential(
        nn.Conv2d(inp, oup, 3, stride, 1, bias=False),
        nn.BatchNorm2d(oup),
        nn.PReLU(oup)
    )

def conv_dw(inp, oup, stride=1):
    return nn.Sequential(
        nn.Conv2d(inp, inp, 3, stride, 1, groups=inp, bias=False),
        nn.BatchNorm2d(inp),
        nn.PReLU(inp),
        nn.Conv2d(inp, oup, 1, 1, 0, bias=False),
        nn.BatchNorm2d(oup),
        nn.PReLU(oup),
    )

class MobileFaceNet(nn.Module):
    def __init__(self, embedding_size=512):
        super(MobileFaceNet, self).__init__()
        self.conv1 = conv_bn(3, 64, 2)
        self.dw1   = conv_dw(64, 64, 1)
        self.conv2 = conv_bn(64, 64, 2)
        self.dw2   = conv_dw(64, 64, 1)
        self.conv3 = conv_bn(64, 128, 2)
        self.dw3   = conv_dw(128, 128, 1)
        self.conv4 = conv_bn(128, 128, 2)
        self.dw4   = conv_dw(128, 128, 1)
        self.conv5 = conv_bn(128, 128, 2)
        self.dw5   = conv_dw(128, 128, 1)
        self.conv6 = conv_bn(128, 128, 2)
        self.dw6   = conv_dw(128, 128, 1)
        self.conv7 = conv_bn(128, 512, 2)
        self.dw7   = conv_dw(512, 512, 1)
        self.linear7 = nn.Conv2d(512, embedding_size, 1, 1, 0, bias=False)
        self.bn7 = nn.BatchNorm2d(embedding_size)
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.linear = nn.Linear(embedding_size, embedding_size, bias=False)
        self.bn8 = nn.BatchNorm1d(embedding_size)

        for m in self.modules():
            if isinstance(m, nn.Conv2d):
                n = m.kernel_size[0] * m.kernel_size[1] * m.out_channels
                m.weight.data.normal_(0, math.sqrt(2. / n))
            elif isinstance(m, nn.BatchNorm2d) or isinstance(m, nn.BatchNorm1d):
                m.weight.data.fill_(1)
                m.bias.data.zero_()

    def forward(self, x):
        x = self.conv1(x)
        x = self.dw1(x)
        x = self.conv2(x)
        x = self.dw2(x)
        x = self.conv3(x)
        x = self.dw3(x)
        x = self.conv4(x)
        x = self.dw4(x)
        x = self.conv5(x)
        x = self.dw5(x)
        x = self.conv6(x)
        x = self.dw6(x)
        x = self.conv7(x)
        x = self.dw7(x)
        x = self.linear7(x)
        x = self.bn7(x)
        x = self.pool(x)
        x = x.view(x.size(0), -1)
        x = self.linear(x)
        x = self.bn8(x)
        return x
