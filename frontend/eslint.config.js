import react from 'eslint-plugin-react';
export default [{
  files: ['src/**/*.{js,jsx}'],
  languageOptions: {ecmaVersion:'latest',sourceType:'module',parserOptions:{ecmaFeatures:{jsx:true}},
    globals:{window:'readonly',document:'readonly',location:'readonly',fetch:'readonly',FormData:'readonly',setInterval:'readonly',clearInterval:'readonly',AbortController:'readonly',TextDecoder:'readonly',navigator:'readonly',localStorage:'readonly',URL:'readonly',Blob:'readonly'}},
  plugins:{react},
  settings:{react:{version:'19.2.5'}},
  rules:{'no-undef':'error','react/jsx-no-undef':'error','react/jsx-uses-react':'error','react/jsx-uses-vars':'error'}
}];
