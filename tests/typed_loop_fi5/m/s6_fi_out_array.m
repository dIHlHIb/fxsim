% S6 products with default FullPrecision fimath, results stored in a preallocated fi array
x = sin((0:3999)'*0.05)*0.9;
T = numerictype(1,16,14);
F = fimath('RoundingMethod','Floor','OverflowAction','Saturate');
g = fi(0.7,1,16,15,F);
u = fi(x,T,F);
y = fi(zeros(numel(u),1),1,16,14,F);
for n = 1:numel(u)
    y(n) = u(n)*g;
end
disp(sum(double(y)));
