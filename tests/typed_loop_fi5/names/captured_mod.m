f = @(x)mod(x,2);
mod = [4 7];
for k = 1:64
    y = abs(f(1));
end
fprintf('%d', y);
