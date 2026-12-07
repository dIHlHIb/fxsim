% S11 NCO using bitsra on the fi phase, fi LUT index conversion
N = 4096;
lut = sin(2*pi*(0:1023)/1024);
F = fimath('RoundingMethod','Floor','OverflowAction','Wrap','SumMode','SpecifyPrecision','SumWordLength',32,'SumFractionLength',0);
T = numerictype(0,32,0);
inc = fi(round(0.0123*2^32),T,F);
ph = fi(0,T,F);
y = zeros(N,1);
for n = 1:N
    ph(:) = ph + inc;
    idx = double(bitsra(ph,22)) + 1;
    y(n) = lut(idx);
end
disp(sum(y));
