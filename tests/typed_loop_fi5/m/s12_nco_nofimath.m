% S12 NCO written with fi(...) numeric constructor each iteration and no loop-external types
N = 4096;
F = fimath('RoundingMethod','Floor','OverflowAction','Wrap','SumMode','SpecifyPrecision','SumWordLength',32,'SumFractionLength',0);
ph = fi(0,0,32,0,F);
inc = fi(52829045,0,32,0,F);
y = zeros(N,1);
for n = 1:N
    ph = ph + inc;
    y(n) = double(ph)/2^32;
end
disp(sum(y));
