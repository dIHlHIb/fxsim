% S10 accumulator with overflow monitoring: abs(double()) compare, counter, max tracking
x = sin((0:3999)'*0.05)*1.9;
T = numerictype(1,16,13);
F = fimath('RoundingMethod','Nearest','OverflowAction','Saturate','SumMode','SpecifyPrecision','SumWordLength',16,'SumFractionLength',13);
u = fi(x,T,F);
acc = fi(0,T,F);
nsat = 0; peak = 0;
for k = 1:numel(u)
    acc(:) = acc*fi(0.99,T,F) + u(k);
    if abs(double(acc)) >= 3.99
        nsat = nsat + 1;
    end
    peak = max(peak, abs(double(acc)));
end
fprintf('%d %.4f\n', nsat, peak);
