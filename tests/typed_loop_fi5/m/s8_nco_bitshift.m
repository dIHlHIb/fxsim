% S8 NCO with a shifted index via double(ph)*2^-22 and mod, plus fi output sample
N = 4096;
lut = sin(2*pi*(0:1023)/1024);
F = fimath('RoundingMethod','Floor','OverflowAction','Wrap','SumMode','SpecifyPrecision','SumWordLength',32,'SumFractionLength',0);
T = numerictype(0,32,0);
inc = fi(round(0.0123*2^32),T,F);
ph = fi(0,T,F);
y = zeros(N,1);
for n = 1:N
    ph(:) = ph + inc;
    idx = mod(floor(double(ph)*2^-22),1024) + 1;
    y(n) = lut(idx);
end
disp(sum(y));
