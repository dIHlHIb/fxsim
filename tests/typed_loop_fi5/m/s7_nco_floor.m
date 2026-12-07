% S7 NCO: 32-bit wrapping phase accumulator, 10-bit LUT index via floor/double
N = 4096;
lut = sin(2*pi*(0:1023)/1024);
F = fimath('RoundingMethod','Floor','OverflowAction','Wrap','SumMode','SpecifyPrecision','SumWordLength',32,'SumFractionLength',0);
T = numerictype(0,32,0);
inc = fi(round(0.0123*2^32),T,F);
ph = fi(0,T,F);
y = zeros(N,1);
for n = 1:N
    ph(:) = ph + inc;
    idx = floor(double(ph)/2^22) + 1;
    y(n) = lut(idx);
end
disp(sum(y));
