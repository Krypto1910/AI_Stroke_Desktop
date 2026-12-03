from torch import nn


class SegNet3D(nn.Module):
    def __init__(self, input_channels, classes, features, convolutions):
        super().__init__()
        channels = (input_channels, *features)
        self.encoders = nn.ModuleList(
            self._block(source, target, count)
            for source, target, count in zip(channels, features, convolutions)
        )
        decoder_channels = (*reversed(features), features[0])
        self.decoders = nn.ModuleList(
            self._block(source, target, count)
            for source, target, count in zip(decoder_channels, decoder_channels[1:], reversed(convolutions))
        )
        self.heads = nn.ModuleList(nn.Conv3d(channels, classes, 1) for channels in decoder_channels[1:])
        self.pool = nn.MaxPool3d(2, return_indices=True)
        self.unpool = nn.MaxUnpool3d(2)

    @staticmethod
    def _block(source, target, count):
        layers = []
        for _ in range(count):
            layers.extend((nn.Conv3d(source, target, 3, padding=1, bias=False),
                           nn.BatchNorm3d(target), nn.ReLU(inplace=True)))
            source = target
        return nn.Sequential(*layers)

    def forward(self, x):
        positions = []
        for encoder in self.encoders:
            x = encoder(x)
            size = x.size()
            x, indices = self.pool(x)
            positions.append((indices, size))
        for decoder, (indices, size) in zip(self.decoders, reversed(positions)):
            x = decoder(self.unpool(x, indices, output_size=size))
        return self.heads[-1](x)
